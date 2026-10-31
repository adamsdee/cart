from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.dependencies import get_db
from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base, DeliveryArea, Provider
from app.services.auth_bootstrap import bootstrap_auth


def _client() -> TestClient:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()
    bootstrap_auth(
        session,
        settings=RuntimeSettings(
            bootstrap_users_json="""
            [
              {"email":"processor@buybetter.ng","name":"Processor","password":"secret","role_codes":["order_processor"]},
              {"email":"qc@buybetter.ng","name":"QC","password":"secret","role_codes":["qc_operator"]},
              {"email":"dispatch@buybetter.ng","name":"Dispatch","password":"secret","role_codes":["logistics_coordinator"]},
              {"email":"tracker@buybetter.ng","name":"Tracker","password":"secret","role_codes":["logistics_tracker"]},
              {"email":"finance@buybetter.ng","name":"Finance","password":"secret","role_codes":["finance_lead"]}
            ]
            """
        ),
    )
    session.add(
        Provider(
            provider_code="fez",
            provider_name="Fez",
            provider_mode="sheet_update",
            requires_manual_update=True,
            service_codes=["standard"],
            coverage_codes=["lagos_mainland"],
            fulfillment_method_codes=["provider_delivery"],
            contact_name="Fez Desk",
            contact_phone="08000000000",
            office_address="Lekki Hub",
            approval_status="approved",
        )
    )
    session.add(
        DeliveryArea(
            store_code="woocommerce",
            delivery_area_code="yaba",
            state_code="LA",
            city_label="Yaba",
            zone_group_code="lagos_mainland",
        )
    )
    session.commit()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    return TestClient(app)


def _login(client: TestClient, email: str) -> None:
    response = client.post("/auth/login", json={"email": email, "password": "secret"})
    assert response.status_code == 200
    csrf_token = client.cookies.get("cart_titan_csrf")
    assert csrf_token
    client.headers.update({"X-CSRF-Token": csrf_token})


def _ymir_payload(order_id: str, sku: str) -> dict:
    return {
        "channel_code": "WOO_ECOM",
        "external_id": order_id,
        "canonical_ref": f"woo_order:{order_id}",
        "occurred_at": "2026-07-09T10:30:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": order_id,
            "occurred_at": "2026-07-09T10:30:00",
            "service_level_code": "standard",
            "coverage_code": "lagos_mainland",
            "delivery_area_code": "yaba",
            "state_code": "LA",
            "checkout_delivery_charge_amount": 2500.0,
            "customer": {"name": "Jane Doe", "email": "jane@example.com", "phone": "08000000000"},
            "line_items": [{"sku": sku, "quantity": 2.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }


def test_phase1_e2e_from_ymir_ingest_to_delivery_and_refund_resolution() -> None:
    client = _client()
    processor = _client()
    qc = _client()
    dispatch = _client()
    tracker = _client()
    finance = _client()
    _login(processor, "processor@buybetter.ng")
    _login(qc, "qc@buybetter.ng")
    _login(dispatch, "dispatch@buybetter.ng")
    _login(tracker, "tracker@buybetter.ng")
    _login(finance, "finance@buybetter.ng")

    delivery_ingest = client.post("/ingest/ymir/orders", json=_ymir_payload("433736", "SKU123"))
    refund_ingest = client.post("/ingest/ymir/orders", json=_ymir_payload("433737", "SKU124"))
    assert delivery_ingest.status_code == 202
    assert refund_ingest.status_code == 202
    delivery_id = delivery_ingest.json()["order_operation_id"]
    refund_id = refund_ingest.json()["order_operation_id"]

    printed = processor.post("/orders/print-batches", json={"order_operation_ids": [delivery_id]})
    assert printed.status_code == 200
    assert processor.post(f"/orders/{delivery_id}/mark-picked", json={"note": "packed"}).status_code == 200
    assert qc.post(f"/orders/{delivery_id}/mark-ready", json={"qc_note": "passed"}).status_code == 200

    assigned = dispatch.post(
        f"/deliveries/{delivery_id}/assign-provider",
        json={"provider_code": "fez", "provider_mode": "sheet_update"},
    )
    assert assigned.status_code == 200
    assignment_id = assigned.json()["status"].removeprefix("provider_assignment:")
    assert dispatch.post(
        f"/deliveries/{delivery_id}/handover",
        json={"handover_mode": "provider_dispatch", "handover_party_type": "provider", "handover_party_ref": "FEZ"},
    ).status_code == 200
    assert tracker.post(
        f"/deliveries/{delivery_id}/status-updates",
        json={
            "provider_code": "fez",
            "provider_assignment_id": assignment_id,
            "update_source_type": "provider_form",
            "provider_status_code": "delivered",
            "mapped_internal_status": "delivered",
            "status_note": "Delivered",
        },
    ).status_code == 200
    completed = tracker.get("/deliveries?bucket=completed")
    assert completed.status_code == 200
    assert completed.json()["items"][0]["id"] == delivery_id

    assert finance.post(
        f"/orders/{refund_id}/payment-snapshots",
        json={
            "payment_provider_code": "paystack",
            "payment_method_code": "card",
            "provider_transaction_ref": "trx_433737",
            "amount_captured": "11500.00",
            "currency_code": "NGN",
            "payment_status": "success",
            "verification_status": "verified",
            "verification_source": "woo_relay",
        },
    ).status_code == 200
    opened = processor.post(
        f"/orders/{refund_id}/resolution-cases",
        json={
            "resolution_type": "cancellation",
            "request_source": "customer_contact",
            "request_channel": "whatsapp",
            "request_reason_code": "customer_request",
            "request_reason_note": "Customer requested refund.",
            "financial_effect_mode": "refund_required",
        },
    )
    assert opened.status_code == 200
    case_id = opened.json()["status"].removeprefix("resolution_case:")
    assert finance.post(f"/resolution-cases/{case_id}/approve", json={"note": "Verified"}).status_code == 200
    assert finance.post(
        f"/resolution-cases/{case_id}/effects",
        json={"effect_type": "refund", "effect_status": "succeeded", "target_system": "paystack", "target_reference": "trx_433737"},
    ).status_code == 200
    assert processor.get("/orders?bucket=closed").status_code == 404
    held = processor.get("/orders?bucket=needs_resolution")
    assert held.status_code == 200
    assert held.json()["items"][0]["id"] == refund_id
    assert held.json()["items"][0]["current_status"] == "needs_resolution"
    refunds = finance.get("/orders?bucket=finance_refunds")
    assert refunds.status_code == 200
    assert refunds.json()["items"][0]["id"] == refund_id
    assert refunds.json()["items"][0]["refund_summary"]["status"] == "reported"

    app.dependency_overrides.clear()
