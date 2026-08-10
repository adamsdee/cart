from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Iterator
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base, FulfillmentRoute, OrderFeedbackMedia, OrderFeedbackRequest, OrderOperation, OrderOperationLine
from app.services.auth_bootstrap import bootstrap_auth
from app.services.order_feedback import _token_hash


def _build_session() -> Session:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    return session_factory()


def _client_with_seed(session: Session) -> TestClient:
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


def _seed_foundation(session: Session) -> OrderOperation:
    bootstrap_auth(
        session,
        settings=RuntimeSettings(
            bootstrap_users_json="""
            [
              {"email":"ops@buybetter.ng","name":"Ops","password":"secret","role_codes":["head_ops"]}
            ]
            """
        ),
    )
    route = FulfillmentRoute(route_code="standard_delivery", route_name="Standard Delivery", handover_mode="provider_dispatch")
    operation = OrderOperation(
        external_order_ref="WOO-433736",
        storefront_code="woocommerce",
        channel_code="ECOM",
        route_code="standard_delivery",
        current_status="delivered",
        payment_state="cleared",
        is_actionable=False,
        customer_ref="ada@example.com",
        customer_name_snapshot="Ada Customer",
        currency_code="NGN",
        order_total_amount=Decimal("148477.78"),
        checkout_delivery_charge_amount=Decimal("2500.00"),
    )
    session.add_all([route, operation])
    session.flush()
    session.add(
        OrderOperationLine(
            order_operation_id=operation.id,
            external_line_ref="line-1",
            product_ref="sku:SKU-001",
            sku="SKU-001",
            product_name_snapshot="Nivea Cream",
            variant_name_snapshot="400ML",
            quantity_ordered=2,
            unit_price_amount=Decimal("4000.00"),
            line_total_amount=Decimal("8000.00"),
        )
    )
    session.commit()
    return operation


def test_order_feedback_link_context_submit_and_order_detail_summary(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.order_feedback.store_order_feedback_media_file",
        lambda **kwargs: type(
            "Stored",
            (),
            {
                "storage_key": f"cart-titan/order-feedback-media/{kwargs['feedback_request_id']}/delivery.jpg",
                "storage_url": "https://files.buybetter.ng/cart-titan/order-feedback-media/delivery.jpg",
            },
        )(),
    )
    with _build_session() as session:
        operation = _seed_foundation(session)
        client = _client_with_seed(session)
        _login(client, "ops@buybetter.ng")

        created = client.post(
            f"/orders/{operation.id}/feedback-requests",
            json={"trigger_event_type": "delivered"},
        )
        assert created.status_code == 200
        created_body = created.json()
        token = created_body["token"]
        assert created_body["public_url"].endswith(f"/order-feedback/{token}")
        assert "WOO-433736" not in token

        context = client.get(f"/public/order-feedback/{token}")
        assert context.status_code == 200
        context_body = context.json()
        assert context_body["order_reference"] == "WOO-433736"
        assert context_body["customer_display_name"] == "Ada Customer"
        assert "customer_ref" not in context_body
        assert "ada@example.com" not in context.text
        assert context_body["lines"] == [
            {
                "product_name_snapshot": "Nivea Cream",
                "variant_name_snapshot": "400ML",
                "quantity_ordered": 2,
            }
        ]

        uploaded = client.post(
            f"/public/order-feedback/{token}/media",
            files={"media_file": ("delivery.jpg", b"fake-jpeg", "image/jpeg")},
        )
        assert uploaded.status_code == 200
        uploaded_body = uploaded.json()
        assert uploaded_body["media"]["media_kind"] == "image"
        assert uploaded_body["media"]["file_name"] == "delivery.jpg"

        submitted = client.post(
            f"/public/order-feedback/{token}/submit",
            json={
                "overall_rating": 2,
                "delivery_rating": 2,
                "order_quality_rating": 4,
                "packaging_rating": 3,
                "item_accuracy_rating": 5,
                "issue_category": "Late delivery",
                "comments": "The order arrived late but complete.",
            },
            headers={"User-Agent": "feedback-test"},
        )
        assert submitted.status_code == 200
        assert submitted.json()["status"] == "submitted"

        duplicate = client.post(f"/public/order-feedback/{token}/submit", json={"overall_rating": 5})
        assert duplicate.status_code == 409

        detail = client.get(f"/orders/{operation.id}")
        assert detail.status_code == 200
        feedback = detail.json()["feedback"]
        assert feedback["request"]["status"] == "submitted"
        assert feedback["response"]["overall_rating"] == 2
        assert feedback["response"]["needs_followup"] is True
        assert feedback["media"][0]["content_type"] == "image/jpeg"
        assert feedback["media"][0]["storage_url"].endswith("/delivery.jpg")

        media_row = session.query(OrderFeedbackMedia).filter_by(feedback_request_id=UUID(created_body["feedback_request_id"])).one()
        assert str(media_row.feedback_response_id) == submitted.json()["feedback_response_id"]


def test_order_feedback_media_accepts_short_video(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.order_feedback.store_order_feedback_media_file",
        lambda **kwargs: type(
            "Stored",
            (),
            {
                "storage_key": f"cart-titan/order-feedback-media/{kwargs['feedback_request_id']}/pickup.webm",
                "storage_url": "https://files.buybetter.ng/cart-titan/order-feedback-media/pickup.webm",
            },
        )(),
    )
    with _build_session() as session:
        operation = _seed_foundation(session)
        client = _client_with_seed(session)
        _login(client, "ops@buybetter.ng")

        created = client.post(f"/orders/{operation.id}/feedback-requests", json={"trigger_event_type": "pickup_completed"})
        token = created.json()["token"]

        uploaded = client.post(
            f"/public/order-feedback/{token}/media",
            files={"media_file": ("pickup.webm", b"fake-webm", "video/webm")},
        )

        assert uploaded.status_code == 200
        assert uploaded.json()["media"]["media_kind"] == "video"
        assert uploaded.json()["media"]["content_type"] == "video/webm"


def test_order_feedback_media_rejects_bad_mime_type(monkeypatch) -> None:
    calls = 0

    def fake_store(**_kwargs):
        nonlocal calls
        calls += 1

    monkeypatch.setattr("app.services.order_feedback.store_order_feedback_media_file", fake_store)
    with _build_session() as session:
        operation = _seed_foundation(session)
        client = _client_with_seed(session)
        _login(client, "ops@buybetter.ng")

        created = client.post(f"/orders/{operation.id}/feedback-requests", json={"trigger_event_type": "delivered"})
        token = created.json()["token"]
        uploaded = client.post(
            f"/public/order-feedback/{token}/media",
            files={"media_file": ("payload.txt", b"not-media", "text/plain")},
        )

        assert uploaded.status_code == 415
        assert calls == 0


def test_order_feedback_media_rejects_image_size_limit() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        client = _client_with_seed(session)
        _login(client, "ops@buybetter.ng")

        created = client.post(f"/orders/{operation.id}/feedback-requests", json={"trigger_event_type": "delivered"})
        token = created.json()["token"]
        uploaded = client.post(
            f"/public/order-feedback/{token}/media",
            files={"media_file": ("huge.jpg", b"x" * (8 * 1024 * 1024 + 1), "image/jpeg")},
        )

        assert uploaded.status_code == 413


def test_order_feedback_media_rejects_invalid_token(monkeypatch) -> None:
    calls = 0

    def fake_store(**_kwargs):
        nonlocal calls
        calls += 1

    monkeypatch.setattr("app.services.order_feedback.store_order_feedback_media_file", fake_store)
    with _build_session() as session:
        _seed_foundation(session)
        client = _client_with_seed(session)

        uploaded = client.post(
            "/public/order-feedback/missing-token/media",
            files={"media_file": ("delivery.jpg", b"fake-jpeg", "image/jpeg")},
        )

        assert uploaded.status_code == 404
        assert calls == 0


def test_order_feedback_rejects_expired_tokens() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        token = "expired-feedback-token"
        session.add(
            OrderFeedbackRequest(
                order_operation_id=operation.id,
                trigger_event_type="delivered",
                token_hash=_token_hash(token),
                public_url=f"https://feedback.buybetter.ng/order-feedback/{token}",
                status="sent",
                expires_at=datetime.now(UTC) - timedelta(days=1),
            )
        )
        session.commit()
        client = _client_with_seed(session)

        response = client.get(f"/public/order-feedback/{token}")

        assert response.status_code == 410
        assert response.json()["detail"] == "feedback link expired"
