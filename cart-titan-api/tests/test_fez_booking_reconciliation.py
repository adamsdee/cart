import httpx
import pytest

from app.main import app
from app.models import FulfillmentEvent, ProviderOrderSubmission
from test_fez_locker_submission import _build_session, _seed_fez_foundation, _seed_auth, _client, _login, _settings


@pytest.mark.parametrize("marker, expected", [("Cart Titan order 519999. Drop Off Code is: PRIVATE", 200), ("Cart Titan order 5199990", 409), ("Same customer's different parcel", 409)])
def test_reconcile_requires_exact_provider_order_identity_and_never_creates_parcel(monkeypatch, marker, expected):
    with _build_session() as db:
        _seed_auth(db)
        order = _seed_fez_foundation(db)
        row = ProviderOrderSubmission(order_operation_id=order.id, provider_code="fez", idempotency_key=f"fez-locker:{order.id}", submission_status="unknown", submitted_by="fixture", attempt_count=1)
        db.add(row)
        db.commit()
        monkeypatch.setattr("app.services.fez_locker.get_settings", _settings)
        def post(url, **kwargs):
            assert url.endswith("/user/authenticate"), "Reconciliation must never POST an order"
            return httpx.Response(200, json={"status": "Success", "authDetails": {"authToken": "fixture"}})
        monkeypatch.setattr("app.services.fez_locker.httpx.post", post)
        monkeypatch.setattr("app.services.fez_locker.httpx.get", lambda *a, **kw: httpx.Response(200, json={"status": "Success", "orderDetails": [{"orderNo": "FEZ-FIXTURE", "orderStatus": "Delivered", "additionalNote": marker, "delivery_OTP": "PRIVATE"}]}))
        try:
            client = _client(db)
            _login(client)
            response = client.post(f"/deliveries/{order.id}/fez-locker/reconcile", json={"provider_reference": "FEZ-FIXTURE", "note": "Reviewed existing reference"})
            assert response.status_code == expected
            db.refresh(row)
            db.refresh(order)
            assert order.current_status == "needs_printing", "Receipt lookup must not fabricate QC or collection"
            assert row.attempt_count == 1
            if expected == 200:
                assert row.provider_reference == "FEZ-FIXTURE" and row.submission_status == "succeeded"
                assert row.response_payload_json == {"orderNo": "FEZ-FIXTURE", "orderStatus": "Delivered"}
                assert db.query(FulfillmentEvent).filter_by(event_type="fez_locker_booking_reconciled").count() == 1
            else:
                assert row.provider_reference is None and row.submission_status == "unknown"
        finally:
            app.dependency_overrides.clear()
