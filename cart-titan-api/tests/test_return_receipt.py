from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.main import app
from app.models import FulfillmentEvent, HandoverRecord, OrderOperation, ProviderAssignment
from app.services.logistics_records import receive_return
from app.services.token_auth import AuthContext
from test_api_workflow import _build_session, _seed_foundation, _client_with_seed, _login
from test_notification_handoff import engine, order_id

PAYLOAD = {"condition":"intact", "reason":"Customer could not be reached", "physically_received":True}
AUTH = AuthContext(1, "receiver@example.invalid", "Receiver", None, ("logistics_lead",), frozenset({"provider_status.update"}))


def handover(order_id):
    return HandoverRecord(order_operation_id=order_id, handover_mode="provider_dispatch", handover_party_type="provider",
        handover_party_ref="carrier-receipt", handover_status="completed", handed_over_by="dispatcher@example.invalid")


@pytest.mark.parametrize("status", ["returned", "delivery_exception"])
def test_receipt_is_audited_idempotent_and_preserves_commercial_facts(status, monkeypatch):
    monkeypatch.setattr("httpx.post", lambda *a, **k: pytest.fail("No external call is allowed on return receipt"))
    with _build_session() as db:
        op = _seed_foundation(db)
        op.current_status = status
        db.add(handover(op.id))
        assignment = ProviderAssignment(order_operation_id=op.id, provider_code="fez", provider_mode="sheet_update", assignment_status="assigned", assigned_by="fixture")
        db.add(assignment)
        db.commit()
        before = (op.order_total_amount, op.payment_state, op.is_actionable, op.placed_at, op.odoo_sale_order_ref)
        client = _client_with_seed(db)
        _login(client, "ops@buybetter.ng")
        assert client.get(f'/orders/{op.id}').json()['can_receive_return']
        assert client.get('/deliveries?bucket=returned').json()['total'] == 0
        for _ in range(2):
            response = client.post(f'/deliveries/{op.id}/receive-return', json=PAYLOAD)
            assert response.status_code == 200, response.text
        db.refresh(op)
        assert op.current_status == "returned_complete"
        assert before == (op.order_total_amount, op.payment_state, op.is_actionable, op.placed_at, op.odoo_sale_order_ref)
        assert client.get('/deliveries?bucket=returned').json()['items'][0]['id'] == str(op.id)
        events = list(db.scalars(select(FulfillmentEvent).where(FulfillmentEvent.event_type == "returned_parcel_received")))
        assert len(events) == 1 and events[0].actor_ref == "ops@buybetter.ng" and events[0].occurred_at
        assert "intact" in events[0].note and PAYLOAD['reason'] in events[0].note
        assert client.post(f'/deliveries/{op.id}/receive-return', json={**PAYLOAD, 'condition':'damaged'}).status_code == 409
        assert client.post(f'/deliveries/{op.id}/status-updates', json={"provider_code":"fez", "provider_assignment_id":str(assignment.id), "update_source_type":"internal_manual", "provider_status_code":"in_progress", "mapped_internal_status":"in_progress"}).status_code == 409
    app.dependency_overrides.clear()


def test_receipt_requires_permission_physical_confirmation_and_handover():
    with _build_session() as db:
        op = _seed_foundation(db)
        op.current_status = "returned"
        db.commit()
        client = _client_with_seed(db)
        _login(client, "processor@buybetter.ng")
        url = f'/deliveries/{op.id}/receive-return'
        assert client.post(url, json=PAYLOAD).status_code == 403
        _login(client, "ops@buybetter.ng")
        assert not client.get(f'/orders/{op.id}').json()['can_receive_return']
        assert client.post(url, json=PAYLOAD).status_code == 409
        db.add(handover(op.id)); db.commit()
        for bad in ({"physically_received":False}, {"reason":"  "}, {"condition":"unknown"}):
            assert client.post(url, json={**PAYLOAD, **bad}).status_code == 422
        op.current_status = "ready"; db.commit()
        assert client.post(url, json=PAYLOAD).status_code == 409
    app.dependency_overrides.clear()


def test_competing_return_receipts_record_once(engine, order_id):
    if engine.dialect.name != "postgresql":
        pytest.skip("Row-lock race runs in the PostgreSQL release gate")
    with Session(engine) as db:
        db.get(OrderOperation, order_id).current_status = "returned"
        db.add(handover(order_id)); db.commit()
    def receive():
        with Session(engine) as db:
            receive_return(db, auth=AUTH, order_id=order_id, **PAYLOAD)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: receive(), range(2)))
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(FulfillmentEvent).where(FulfillmentEvent.event_type == "returned_parcel_received")) == 1


def test_processing_replay_does_not_reopen_a_physically_received_return():
    from test_fulfillment_choice_recovery import source
    from app.services.ymir_ingest import ingest_ymir_normalized_order
    with _build_session() as db:
        payload = source()
        oid, _ = ingest_ymir_normalized_order(db, payload)
        op = db.get(OrderOperation, oid)
        op.current_status = "returned"
        db.add(handover(oid)); db.commit()
        receive_return(db, auth=AUTH, order_id=oid, **PAYLOAD)
        ingest_ymir_normalized_order(db, payload)
        db.refresh(op)
        assert op.current_status == "returned_complete"
        assert db.scalar(select(func.count()).select_from(FulfillmentEvent).where(FulfillmentEvent.event_type == "returned_parcel_received")) == 1
