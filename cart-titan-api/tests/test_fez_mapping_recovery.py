from copy import deepcopy

import httpx
import pytest

from app.api.routes.ingest import _latest_provider_status_code
from app.main import app
from app.models import OrderOperation, ProviderOrderSubmission
from app.services.fez_locker import deliver_pending_fez_bookings
from app.services.ymir_ingest import ingest_ymir_normalized_order
from test_fez_locker_submission import _build_session, _client, _seed_fez_foundation, _settings


def envelope():
    return {
        "external_id": "woo_order:fixture-locker", "source_system": "woocommerce", "channel_code": "ECOM",
        "payload": {
            "external_order_id": "fixture-locker", "source_order_status": "completed",
            "payment_state": "cleared", "is_actionable": True,
            "route_code": "abuja_fez_locker_pickup", "locker_location_code": "abuja_apo_ap_locker",
            "fulfillment_method_code": "locker_pickup", "service_level_code": "locker",
            "customer": {"name": "Fixture", "phone": "08000000000"},
            "total": 7000, "checkout_delivery_charge_amount": 2500,
            "line_items": [{"id": "1", "sku": "FIXTURE", "quantity": 1, "unit_price": 4500}],
        },
    }


def test_recovered_locker_replay_preserves_one_booking_and_holds_conflicting_update(monkeypatch):
    with _build_session() as db:
        _seed_fez_foundation(db)
        monkeypatch.setattr("app.services.fez_locker.get_settings", lambda: _settings(auto_submit=True))
        creates = []

        def post(url, **kwargs):
            if url.endswith("/user/authenticate"):
                return httpx.Response(200, json={"status": "Success", "authDetails": {"authToken": "fixture"}})
            creates.append(kwargs["json"][0])
            return httpx.Response(200, json={"status": "Success", "orderNos": {"fixture-locker": "FEZ-FIXTURE"}})

        monkeypatch.setattr("app.services.fez_locker.httpx.post", post)
        source = envelope()
        op_id, _ = ingest_ymir_normalized_order(db, source)
        ingest_ymir_normalized_order(db, deepcopy(source))
        assert creates == []
        deliver_pending_fez_bookings(db)
        assert len(creates) == 1
        assert creates[0]["lockerID"] == "2100016566"
        source["payload"].update(route_code="standard_delivery", locker_location_code=None)
        ingest_ymir_normalized_order(db, source)
        op = db.get(OrderOperation, op_id)
        assert op.route_code == "abuja_fez_locker_pickup"
        assert op.pickup_location_code == "abuja_apo_ap_locker"
        assert op.current_status == "needs_reconciliation"
        assert not op.is_actionable
        assert op.reconciliation_block_reasons == ["fulfillment_mapping_requires_review"]
        assert len(creates) == 1
        row = db.query(ProviderOrderSubmission).filter_by(order_operation_id=op_id).one()
        assert row.provider_reference == "FEZ-FIXTURE"


@pytest.mark.parametrize("mutation", [
    {"fulfillment_mapping_issue": "Conflicting shipping selections"},
    {"locker_location_code": "abuja_unknown"},
])
def test_unresolved_mapping_never_books_and_is_visible(monkeypatch, mutation):
    with _build_session() as db:
        _seed_fez_foundation(db)
        monkeypatch.setattr("app.services.fez_locker.get_settings", lambda: _settings(auto_submit=True))
        monkeypatch.setattr("app.services.fez_locker.httpx.post", lambda *a, **kw: pytest.fail("No external request expected"))
        source = envelope()
        source["payload"].update(mutation)
        op_id, _ = ingest_ymir_normalized_order(db, source)
        ingest_ymir_normalized_order(db, source)
        op = db.get(OrderOperation, op_id)
        assert op.current_status == "needs_reconciliation"
        assert not op.is_actionable
        assert not db.query(ProviderOrderSubmission).filter_by(order_operation_id=op_id).all()
        try:
            result = _client(db).get("/ingest/ymir/orders/fixture-locker/provider-submissions")
            assert result.status_code == 200
            assert result.json()["booking_block_reasons"] == ["fulfillment_mapping_requires_review"]
        finally:
            app.dependency_overrides.clear()


@pytest.mark.parametrize("payload, expected", [
    ({"status": "Success", "orderNos": {"fixture": "FEZ-FIXTURE"}}, None),
    ({"status": "Success", "orderStatus": "Delivered"}, "Delivered"),
    ({"status": "ready_for_pickup"}, "ready_for_pickup"),
    ({"status": "Error"}, None),
])
def test_transport_envelope_is_not_a_carrier_status(payload, expected):
    row = ProviderOrderSubmission(response_payload_json=payload)
    assert _latest_provider_status_code([row]) == expected
