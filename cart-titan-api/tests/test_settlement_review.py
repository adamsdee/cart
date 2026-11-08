from __future__ import annotations

from collections.abc import Iterator
import json
import base64
import hmac
import hashlib

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base
from app.services.auth_bootstrap import bootstrap_auth


def _build_session() -> Session:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    return session_factory()


def _client(session: Session) -> TestClient:
    def override_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_db
    return TestClient(app)


def _seed_users(session: Session) -> None:
    bootstrap_auth(
        session,
        settings=RuntimeSettings(
            bootstrap_users_json="""
            [
              {"email":"finance@buybetter.ng","name":"Finance","password":"secret","role_codes":["finance_lead"]},
              {"email":"processor@buybetter.ng","name":"Processor","password":"secret","role_codes":["order_processor"]}
            ]
            """
        ),
    )


def _login(client: TestClient, email: str) -> None:
    response = client.post("/auth/login", json={"email": email, "password": "secret"})
    assert response.status_code == 200
    csrf_token = client.cookies.get("cart_titan_csrf")
    assert csrf_token
    client.headers.update({"X-CSRF-Token": csrf_token})


def test_finance_can_list_settlement_review_batches(monkeypatch) -> None:
    session = _build_session()
    _seed_users(session)
    captured: dict[str, object] = {}

    class Response:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {
                "items": [
                    {
                        "provider_code": "paystack",
                        "settlement_reference": "11700253",
                        "gross_amount": "6532453.83",
                        "fee_amount": "80669.81",
                        "net_amount": "6451784.02",
                        "matched_count": 88,
                        "open_exception_count": 5,
                        "transaction_count": 93,
                        "status": "action_needed",
                    }
                ],
                "total": 1,
                "limit": 100,
                "offset": 0,
                "summary": {"action_needed": 1},
            }

    def fake_get(url: str, *, params: dict[str, object], headers: dict[str, str], timeout: int) -> Response:
        captured.update({"url": url, "params": params, "headers": headers, "timeout": timeout})
        return Response()

    monkeypatch.setattr(
        "app.services.settlement_review.get_settings",
        lambda: RuntimeSettings(ymir_admin_base_url="https://ymir.test", ymir_api_token="ymir-secret", ymir_request_timeout_seconds=7),
    )
    monkeypatch.setattr("app.services.settlement_review.httpx.get", fake_get)

    with _client(session) as client:
        _login(client, "finance@buybetter.ng")
        response = client.get("/settlements?provider=paystack&search=11700253")

    assert response.status_code == 200
    payload = response.json()
    assert payload["items"][0]["settlement_reference"] == "11700253"
    assert payload["items"][0]["open_exception_count"] == 5
    assert captured == {
        "url": "https://ymir.test/internal/finance/settlements",
        "params": {"provider": "paystack", "search": "11700253", "limit": 100, "offset": 0},
        "headers": {"Authorization": "Bearer ymir-secret"},
        "timeout": 7,
    }
    app.dependency_overrides.clear()


def test_order_processor_cannot_read_settlement_review(monkeypatch) -> None:
    session = _build_session()
    _seed_users(session)
    monkeypatch.setattr(
        "app.services.settlement_review.get_settings",
        lambda: RuntimeSettings(ymir_admin_base_url="https://ymir.test", ymir_api_token="ymir-secret"),
    )

    with _client(session) as client:
        _login(client, "processor@buybetter.ng")
        response = client.get("/settlements")

    assert response.status_code == 403
    app.dependency_overrides.clear()


def test_finance_settlement_detail_preserves_not_found(monkeypatch) -> None:
    session = _build_session()
    _seed_users(session)

    class Response:
        status_code = 404

        def raise_for_status(self) -> None:
            raise AssertionError("404 should be handled before raise_for_status")

    monkeypatch.setattr(
        "app.services.settlement_review.get_settings",
        lambda: RuntimeSettings(ymir_admin_base_url="https://ymir.test", ymir_api_token="ymir-secret"),
    )
    monkeypatch.setattr("app.services.settlement_review.httpx.get", lambda *args, **kwargs: Response())

    with _client(session) as client:
        _login(client, "finance@buybetter.ng")
        response = client.get("/settlements/paystack/missing")

    assert response.status_code == 404
    assert response.json()["detail"] == "settlement_not_found"
    app.dependency_overrides.clear()


def test_finance_can_resolve_settlement_exception_through_ymir(monkeypatch) -> None:
    session = _build_session()
    _seed_users(session)
    captured: dict[str, object] = {}

    class Response:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {
                "status": "resolved",
                "exception_id": "11111111-1111-1111-1111-111111111111",
                "resolution_action": "attach_missing_payment",
            }

    def fake_post(method: str, url: str, *, params=None, content: bytes, headers: dict[str, str], timeout: int) -> Response:
        captured.update({"url": url, "json": json.loads(content), "headers": headers, "timeout": timeout})
        encoded, signature = headers["X-Settlement-Actor"].split(".")
        expected = base64.urlsafe_b64encode(hmac.new(b"ymir-secret",encoded.encode(),hashlib.sha256).digest()).decode().rstrip("=")
        assert hmac.compare_digest(expected, signature)
        claims = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        assert claims["email"] == "finance@buybetter.ng"
        assert claims["body_sha256"] == hashlib.sha256(content).hexdigest()
        assert claims["method"] == method == "POST"
        return Response()
        return Response()

    monkeypatch.setattr(
        "app.services.settlement_review.get_settings",
        lambda: RuntimeSettings(ymir_admin_base_url="https://ymir.test", ymir_api_token="ymir-secret", ymir_request_timeout_seconds=7),
    )
    monkeypatch.setattr("app.services.settlement_review.httpx.request", fake_post)

    with _client(session) as client:
        _login(client, "finance@buybetter.ng")
        response = client.post(
            "/settlements/exceptions/11111111-1111-1111-1111-111111111111/resolve",
            json={"action": "attach_missing_payment", "payment_verification_id": "payment-1"},
        )

    assert response.status_code == 200
    assert response.json()["status"] == "resolved"
    assert captured == {
        "url": "https://ymir.test/internal/finance/settlement-exceptions/11111111-1111-1111-1111-111111111111/resolve",
        "json": {"action": "attach_missing_payment", "payment_verification_id": "payment-1"},
        "headers": captured["headers"],
        "timeout": 7,
    }
    assert captured["headers"]["Authorization"] == "Bearer ymir-secret"
    assert "X-Settlement-Actor" in captured["headers"]
    app.dependency_overrides.clear()


def test_finance_can_post_clean_settlement_to_odoo_through_ymir(monkeypatch) -> None:
    session = _build_session()
    _seed_users(session)
    captured: dict[str, object] = {}

    class Response:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {
                "status": "posted",
                "provider_code": "paystack",
                "settlement_reference": "11700253",
                "odoo_move_id": 901,
                "odoo_move_name": "MISC/2026/0001",
                "blocking_reasons": [],
            }

    def fake_post(method: str, url: str, *, params=None, content: bytes, headers: dict[str, str], timeout: int) -> Response:
        captured.update({"url": url, "json": json.loads(content), "headers": headers, "timeout": timeout})
        encoded, signature = headers["X-Settlement-Actor"].split(".")
        expected = base64.urlsafe_b64encode(hmac.new(b"ymir-secret",encoded.encode(),hashlib.sha256).digest()).decode().rstrip("=")
        assert hmac.compare_digest(expected, signature)
        claims = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        assert claims["email"] == "finance@buybetter.ng"
        assert claims["body_sha256"] == hashlib.sha256(content).hexdigest()
        assert claims["method"] == method == "POST"
        return Response()
        return Response()

    monkeypatch.setattr(
        "app.services.settlement_review.get_settings",
        lambda: RuntimeSettings(ymir_admin_base_url="https://ymir.test", ymir_api_token="ymir-secret", ymir_request_timeout_seconds=7),
    )
    monkeypatch.setattr("app.services.settlement_review.httpx.request", fake_post)

    with _client(session) as client:
        _login(client, "finance@buybetter.ng")
        response = client.post(
            "/settlements/paystack/11700253/post-to-odoo",
            json={"review_token": "reviewed-current-evidence"},
        )

    assert response.status_code == 200
    assert response.json()["odoo_move_name"] == "MISC/2026/0001"
    assert captured == {
        "url": "https://ymir.test/internal/finance/settlements/paystack/11700253/post-to-odoo",
        "json": {"review_token": "reviewed-current-evidence"},
        "headers": captured["headers"],
        "timeout": 7,
    }
    assert captured["headers"]["Authorization"] == "Bearer ymir-secret"
    assert "X-Settlement-Actor" in captured["headers"]
    app.dependency_overrides.clear()
