from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.dependencies import get_db
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base, OrderOperation


def test_ymir_normalized_order_ingest_is_idempotent_and_creates_queue_row() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "433736",
        "canonical_ref": "woo_order:433736",
        "occurred_at": "2026-07-09T10:30:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "433736",
            "occurred_at": "2026-07-09T10:30:00",
            "service_level_code": "extended",
            "checkout_delivery_charge_amount": 2500.0,
            "customer": {"name": "Jane Doe", "email": "jane@example.com", "phone": "08000000000"},
            "line_items": [{"sku": "SKU123", "quantity": 2.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }

    first = client.post("/ingest/ymir/orders", json=payload)
    second = client.post("/ingest/ymir/orders", json=payload)

    assert first.status_code == 202
    assert second.status_code == 202
    assert first.json()["status"] == "created"
    assert second.json()["status"] == "existing"
    assert second.json()["order_operation_id"] == first.json()["order_operation_id"]
    operation = session.query(OrderOperation).one()
    assert operation.service_level_code == "extended"

    app.dependency_overrides.clear()
