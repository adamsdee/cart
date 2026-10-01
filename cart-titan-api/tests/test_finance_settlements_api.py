from __future__ import annotations

from collections.abc import Iterator

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import RuntimeSettings, get_settings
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


def _login(client: TestClient, email: str, password: str = "secret") -> None:
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    csrf_token = client.cookies.get("cart_titan_csrf")
    assert csrf_token
    client.headers.update({"X-CSRF-Token": csrf_token})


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


def test_finance_settlements_proxy_lists_batches(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_request(method: str, url: str, **kwargs) -> httpx.Response:
        captured["method"] = method
        captured["url"] = url
        captured["params"] = kwargs.get("params")
        captured["headers"] = kwargs.get("headers")
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": "paystack:11700253",
                        "provider_code": "paystack",
                        "settlement_reference": "11700253",
                        "status": "action_needed",
                    }
                ],
                "total": 1,
                "limit": 50,
                "offset": 0,
            },
        )

    monkeypatch.setenv("CART_TITAN_YMIR_ADMIN_BASE_URL", "https://ymir.example.test")
    monkeypatch.setenv("CART_TITAN_YMIR_API_TOKEN", "token")
    monkeypatch.setattr("app.services.settlement_review.httpx.request", fake_request)
    get_settings.cache_clear()

    session = _build_session()
    try:
        _seed_users(session)
        client = _client(session)
        _login(client, "finance@buybetter.ng")

        response = client.get("/finance/settlements?status=action_needed")

        assert response.status_code == 200
        assert response.json()["total"] == 1
        assert captured["method"] == "GET"
        assert captured["url"] == "https://ymir.example.test/internal/finance/settlements"
        assert captured["params"] == {"limit": 50, "offset": 0, "status": "action_needed"}
        assert captured["headers"] == {"Authorization": "Bearer token"}
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        session.close()


def test_finance_settlement_post_requires_finance_lead(monkeypatch) -> None:
    monkeypatch.setenv("CART_TITAN_YMIR_ADMIN_BASE_URL", "https://ymir.example.test")
    monkeypatch.setenv("CART_TITAN_YMIR_API_TOKEN", "token")
    get_settings.cache_clear()

    session = _build_session()
    try:
        _seed_users(session)
        client = _client(session)
        _login(client, "processor@buybetter.ng")

        response = client.post("/finance/settlements/paystack/11700253/post-to-odoo", json={})

        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        session.close()


def test_finance_settlement_post_forwards_ymir_readiness_block(monkeypatch) -> None:
    def fake_request(method: str, url: str, **kwargs) -> httpx.Response:
        return httpx.Response(
            409,
            json={"detail": {"code": "settlement_not_ready_for_odoo", "blocking_reasons": ["open exceptions"]}},
        )

    monkeypatch.setenv("CART_TITAN_YMIR_ADMIN_BASE_URL", "https://ymir.example.test")
    monkeypatch.setenv("CART_TITAN_YMIR_API_TOKEN", "token")
    monkeypatch.setattr("app.services.settlement_review.httpx.request", fake_request)
    get_settings.cache_clear()

    session = _build_session()
    try:
        _seed_users(session)
        client = _client(session)
        _login(client, "finance@buybetter.ng")

        response = client.post("/finance/settlements/paystack/11700253/post-to-odoo", json={})

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "settlement_not_ready_for_odoo"
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        session.close()
