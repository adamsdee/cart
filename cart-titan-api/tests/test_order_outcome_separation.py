"""CT-023: independent fulfilment, case and refund outcomes through the API."""
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.main import app
from app.models import FulfillmentEvent, OrderOperationLine, ResolutionCase, ResolutionExecutionEffect
from app.repositories.operations import get_order_operation_context
from app.services.order_financials import refund_summary, review_legacy_outcomes
from app.services.ymir_ingest import _update_existing_operation_from_ymir
from test_api_workflow import _build_session, _seed_foundation, _client_with_seed, _login
from test_stock_resolutions import decide, fake_gateway, request


@pytest.fixture
def order_context():
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = "ready_to_pack"
        db.commit()
        client = _client_with_seed(db)
        _login(client, "processor@buybetter.ng")
        yield db, order, client
    app.dependency_overrides.clear()


def source_update(db, order, status="refunded", modified="2026-10-25T10:00:00+00:00"):
    _update_existing_operation_from_ymir(db, operation=order,
        payload={"source_order_status": status, "source_modified_at": modified,
                 "occurred_at": modified, "payment_state": "cleared"},
        envelope={"source_system": "woocommerce"}, allow_auto_reconcile=False)
    db.refresh(order)


@pytest.mark.parametrize("email", ["processor@buybetter.ng", "cs@buybetter.ng", "finance@buybetter.ng", "ops@buybetter.ng"])
def test_orders_never_expose_the_retired_queues(order_context, email):
    _, _, client = order_context
    _login(client, email)
    response = client.get("/orders?bucket=needs_resolution")
    assert response.status_code == 200
    assert not {"closed", "refunded", "finance_refunds"}.intersection(row["key"] for row in response.json()["buckets"])
    for bucket in ["closed", "refunded"]:
        assert client.get(f"/orders?bucket={bucket}").status_code == 404
    assert client.get("/deliveries?bucket=closed").status_code in {403, 404}


@pytest.mark.parametrize("email", ["processor@buybetter.ng", "cs@buybetter.ng", "qc@buybetter.ng", "dispatch@buybetter.ng", "tracker@buybetter.ng", "lead@buybetter.ng"])
def test_finance_refund_slice_rejects_operational_roles(order_context, email):
    _, _, client = order_context
    _login(client, email)
    assert client.get("/orders?bucket=finance_refunds").status_code == 403


def test_source_refund_preserves_delivered_order_and_is_not_provider_confirmation(order_context):
    db, order, client = order_context
    order.current_status = "delivered"
    db.commit()
    source_update(db, order)
    source_update(db, order)
    assert order.current_status == "delivered"
    assert db.query(FulfillmentEvent).filter_by(event_type="source_refund_reported").count() == 1
    _login(client, "cs@buybetter.ng")
    detail = client.get(f"/orders/{order.id}").json()
    assert detail["refund_summary"]["status"] == "reported"
    assert detail["refund_summary"]["confirmed_amount"] == "0"
    assert not detail["fulfilment_on_hold"]
    assert client.get("/orders?bucket=completed").json()["total"] == 1
    _login(client, "finance@buybetter.ng")
    financial = client.get("/orders?bucket=finance_refunds").json()
    assert financial["total"] == 1
    assert financial["items"][0]["current_status"] == "delivered"
    assert any(row["key"] == "finance_refunds" and row["count"] == 1 for row in financial["buckets"])
    source_update(db, order, "processing", "2026-10-25T11:00:00+00:00")
    assert order.current_status == "delivered"


def test_open_refund_review_does_not_erase_completed_reporting(order_context):
    db, order, client = order_context
    order.current_status = "delivered"
    db.add(ResolutionCase(order_operation_id=order.id, resolution_type="refund", resolution_stage="post_delivery",
        current_status="awaiting_review", request_source="customer_service", request_channel="phone", requires_approval=True))
    db.commit()
    assert client.get("/orders?bucket=completed").json()["total"] == 1
    assert client.get("/orders?bucket=needs_resolution").json()["total"] == 1
    detail = client.get(f"/orders/{order.id}").json()
    assert detail["fulfilment_status"] == "delivered"
    assert not detail["fulfilment_on_hold"]


def test_predispatch_source_refund_is_held_once_without_inventing_cancellation(order_context):
    db, order, client = order_context
    source_update(db, order)
    source_update(db, order)
    assert order.current_status == "needs_resolution"
    assert not order.is_actionable
    assert db.query(ResolutionCase).count() == 1
    assert client.post(f"/orders/{order.id}/mark-picked", json={}).status_code == 409
    assert client.get("/orders?bucket=needs_resolution").json()["total"] == 1
    source_update(db, order, "processing", "2026-10-25T12:00:00+00:00")
    assert client.post(f"/orders/{order.id}/mark-picked", json={}).status_code == 409


def execute_refund(db, order, client, monkeypatch, *, full=False, pending=False):
    fake_gateway(monkeypatch, first_status="awaiting_refund" if pending else "completed")
    line = db.scalar(select(OrderOperationLine).where(OrderOperationLine.order_operation_id == order.id))
    case = client.post(f"/orders/{order.id}/mark-pending", json=request(line)).json()
    if full:
        _login(client, "cs@buybetter.ng")
        chosen = client.post(f"/orders/{order.id}/stock-resolutions/decision", json={
            "outcome": "cancel_order", "customer_confirmed": True, "contact_channel": "phone",
            "note": "Customer requested the whole order cancelled", "items": []})
    else:
        chosen = decide(client, order, case)
    assert chosen.status_code == 200, chosen.text
    _login(client, "finance@buybetter.ng")
    assert client.post(f"/orders/{order.id}/stock-resolutions/approve", json={"note": "Finance approves the agreed refund"}).status_code == 200
    response = client.post(f"/orders/{order.id}/stock-resolutions/execute")
    assert response.status_code == 200, response.text
    db.refresh(order)
    return response.json()


def test_partial_refund_and_case_closure_do_not_replace_delivery(order_context, monkeypatch):
    db, order, client = order_context
    result = execute_refund(db, order, client, monkeypatch)
    assert result["status"] == "closed"
    assert order.current_status == "needs_printing"  # No initial print in this fixture.
    order.current_status = "delivered"
    db.commit()
    _login(client, "cs@buybetter.ng")
    detail = client.get(f"/orders/{order.id}").json()
    assert detail["current_status"] == "delivered"
    assert detail["refund_summary"]["status"] == "partially_refunded"
    assert detail["resolution_history"][0]["status"] == "closed"
    assert detail["resolution_history"][0]["customer_confirmed"]
    assert detail["resolution_history"][0]["items"][0]["sku"]
    assert client.get("/orders?bucket=completed").json()["total"] == 1
    _login(client, "finance@buybetter.ng")
    assert client.get("/orders?bucket=finance_refunds").json()["total"] == 1
    client.post(f"/orders/{order.id}/stock-resolutions/execute")
    assert client.get(f"/orders/{order.id}").json()["refund_summary"] == detail["refund_summary"]


def test_full_refund_is_cancelled_and_visible_in_finance(order_context, monkeypatch):
    db, order, client = order_context
    execute_refund(db, order, client, monkeypatch, full=True)
    assert order.current_status == "cancelled_complete"
    detail = client.get(f"/orders/{order.id}").json()
    assert detail["refund_summary"]["status"] == "fully_refunded"
    assert client.get("/orders?bucket=cancelled").json()["total"] == 1
    assert client.get("/orders?bucket=finance_refunds").json()["total"] == 1


def test_pending_refund_is_an_open_obligation_and_blocks_picking(order_context, monkeypatch):
    db, order, client = order_context
    result = execute_refund(db, order, client, monkeypatch, pending=True)
    assert result["status"] == "awaiting_refund"
    detail = client.get(f"/orders/{order.id}").json()
    assert detail["refund_summary"]["status"] == "pending"
    assert Decimal(detail["refund_summary"]["pending_amount"]) > 0
    assert detail["refund_summary"]["confirmed_amount"] == "0"
    assert detail["fulfilment_on_hold"]
    assert detail["fulfilment_status"] == "ready_to_pack"
    assert detail["resolution_history"][0]["status"] != "closed"
    _login(client, "processor@buybetter.ng")
    assert client.post(f"/orders/{order.id}/mark-picked", json={}).status_code == 409


@pytest.mark.parametrize("legacy", ["closed", "refunded_complete"])
def test_ambiguous_legacy_records_stay_discoverable_and_blocked(order_context, legacy):
    db, order, client = order_context
    order.current_status = legacy
    order.is_actionable = True  # A stale boolean must not bypass protection.
    db.commit()
    assert client.get("/orders?bucket=needs_resolution").json()["total"] == 1
    assert client.post(f"/orders/{order.id}/mark-picked", json={}).status_code == 409
    report = review_legacy_outcomes(db)
    assert report[0]["outcome"] == "needs_review"
    assert order.current_status == legacy
    assert db.query(ResolutionCase).count() == 0
    review_legacy_outcomes(db, apply=True)
    db.commit()
    assert order.current_status == "needs_resolution"
    assert not order.is_actionable
    assert db.query(ResolutionCase).count() == 1
    assert review_legacy_outcomes(db, apply=True) == []
    assert db.query(ResolutionCase).count() == 1
    audit = db.query(FulfillmentEvent).filter_by(event_type="legacy_outcome_reviewed").one()
    assert audit.from_status == legacy


@pytest.mark.parametrize("outcome,event_type", [("delivered", "provider_status_updated"), ("pickup_completed", "pickup_completed"), ("cancelled_complete", "stock_resolution_applied")])
def test_legacy_mapping_uses_recorded_outcome_not_refund_label(order_context, outcome, event_type):
    db, order, client = order_context
    order.current_status = "closed"
    db.add(FulfillmentEvent(order_operation_id=order.id, event_type=event_type, to_status=outcome,
        actor_type="system", actor_ref="historical-fixture", occurred_at=datetime.now(UTC)))
    db.commit()
    report = review_legacy_outcomes(db, apply=True)
    db.commit()
    assert report[0]["outcome"] == outcome
    assert order.current_status == outcome
    assert not order.is_actionable
    assert db.query(FulfillmentEvent).filter_by(event_type="legacy_outcome_reviewed").count() == 1


def test_refund_effect_without_amount_is_not_a_closed_order_outcome(order_context):
    db, order, client = order_context
    _login(client, "cs@buybetter.ng")
    opened = client.post(f"/orders/{order.id}/resolution-cases", json={
        "resolution_type": "cancellation", "request_channel": "phone", "request_source": "customer_service",
        "request_reason_code": "customer_request", "request_reason_note": "Customer requests cancellation"})
    assert opened.status_code == 200, opened.text
    case = db.query(ResolutionCase).one()
    _login(client, "finance@buybetter.ng")
    # Cancellation approval follows its existing operational approver permission.
    _login(client, "ops@buybetter.ng")
    assert client.post(f"/resolution-cases/{case.id}/approve", json={"note": "Approved"}).status_code == 200
    response = client.post(f"/resolution-cases/{case.id}/effects", json={
        "effect_type": "refund", "effect_status": "succeeded", "target_system": "manual_finance",
        "target_reference": "MANUAL-REPORT-ONLY", "note": "Reported by finance"})
    assert response.status_code == 200, response.text
    db.refresh(order);db.refresh(case)
    assert order.current_status == "needs_resolution"
    assert case.current_status == "needs_review"
    assert refund_summary(get_order_operation_context(db, order.id))["status"] == "reported"


def test_source_revision_does_not_replace_newer_financial_provenance(order_context):
    db, order, _ = order_context
    source_update(db, order)
    snapshot = dict(order.refund_source_snapshot)
    source_update(db, order, modified="2026-10-24T09:00:00+00:00")
    assert order.refund_source_snapshot == snapshot


def test_zero_record_historical_audit_does_not_write(order_context):
    db, _, _ = order_context
    before = db.query(FulfillmentEvent).count()
    assert review_legacy_outcomes(db) == []
    assert db.query(FulfillmentEvent).count() == before


def test_legacy_refund_obligation_without_amount_is_still_visible_to_finance(order_context):
    db, order, client = order_context
    db.add(ResolutionCase(order_operation_id=order.id, resolution_type="cancellation", resolution_stage="pre_handover",
        current_status="awaiting_review", request_source="customer_service", request_channel="phone",
        financial_effect_mode="refund_required", requires_approval=True))
    db.commit()
    _login(client, "finance@buybetter.ng")
    response = client.get("/orders?bucket=finance_refunds")
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["refund_summary"]["status"] == "pending"
    assert "amount needs review" in response.json()["items"][0]["refund_summary"]["label"]


def test_cs_sees_refund_status_without_native_execution_payload(order_context, monkeypatch):
    db, order, client = order_context
    execute_refund(db, order, client, monkeypatch)
    _login(client, "cs@buybetter.ng")
    case = client.get(f"/orders/{order.id}/stock-resolutions").json()["items"][0]
    assert "native_preview" not in case["decision"]
    assert "source" not in case["decision"]
    assert "result" not in case["effects"][0]
    assert client.get(f"/orders/{order.id}").json()["refund_summary"]["status"] == "partially_refunded"
    _login(client, "finance@buybetter.ng")
    assert "result" in client.get(f"/orders/{order.id}/stock-resolutions").json()["items"][0]["effects"][0]


def test_stale_source_cannot_replace_executed_contents_or_outcome(order_context, monkeypatch):
    db, order, client = order_context
    execute_refund(db, order, client, monkeypatch)
    final_total = order.order_total_amount
    final_quantity = sum(db.scalars(select(OrderOperationLine.quantity_ordered).where(OrderOperationLine.order_operation_id == order.id)))
    _update_existing_operation_from_ymir(db, operation=order, payload={
        "source_order_status": "cancelled", "source_modified_at": "2020-01-01T00:00:00Z",
        "payment_state": "cleared", "total": "99999", "line_items": [{"sku":"STALE","name":"Old snapshot","quantity":9,"unit_price":11111}]},
        envelope={"source_system":"woocommerce"}, allow_auto_reconcile=False)
    assert order.current_status == "needs_printing"
    assert order.order_total_amount == final_total
    assert sum(db.scalars(select(OrderOperationLine.quantity_ordered).where(OrderOperationLine.order_operation_id == order.id))) == final_quantity


def test_multiple_incidents_preserve_the_closed_case_and_the_new_open_case(order_context):
    db, order, client = order_context
    order.current_status = 'needs_printing'
    db.commit()
    assert client.post('/orders/print-batches', json={'order_operation_ids':[str(order.id)]}).status_code == 200
    line = db.scalar(select(OrderOperationLine).where(OrderOperationLine.order_operation_id == order.id))
    first = client.post(f'/orders/{order.id}/mark-pending', json=request(line))
    assert first.status_code == 200
    assert client.post(f'/orders/{order.id}/stock-resolutions/found-original', json={'note':'Found the original product in overflow'}).status_code == 200
    second = client.post(f'/orders/{order.id}/mark-pending', json=request(line))
    assert second.status_code == 200
    assert second.json()['id'] != first.json()['id']
    detail = client.get(f'/orders/{order.id}').json()
    assert len(detail['resolution_history']) == 2
    assert {case['status'] for case in detail['resolution_history']} == {'closed','requested'}
    assert detail['fulfilment_status'] == 'ready_to_pack'
    assert detail['fulfilment_on_hold']


def test_operational_refund_initiation_does_not_grant_finance_review(order_context):
    from app.models import AuthRole, AuthUser
    db, _, client = order_context
    user=db.scalar(select(AuthUser).where(AuthUser.email=='lead@buybetter.ng'))
    user.roles=[db.scalar(select(AuthRole).where(AuthRole.code=='logistics_lead'))]
    db.commit()
    _login(client,'lead@buybetter.ng')
    assert client.get('/orders?bucket=finance_refunds').status_code == 403


def test_source_report_after_partial_refund_keeps_unconfirmed_money_explicit(order_context, monkeypatch):
    db, order, client = order_context
    execute_refund(db, order, client, monkeypatch)
    order.current_status = 'delivered'
    db.commit()
    source_update(db, order)
    summary = client.get(f'/orders/{order.id}').json()['refund_summary']
    assert summary['status'] == 'partially_refunded'
    assert summary['source_reported'] and summary['requires_review']
    assert 'additional confirmation needed' in summary['label']


def test_history_uses_saved_swap_prices_and_case_specific_refund(order_context, monkeypatch):
    db, order, client = order_context
    line = db.scalar(select(OrderOperationLine).where(OrderOperationLine.order_operation_id == order.id))
    original_name = line.product_name_snapshot
    original_amount = (Decimal(str(line.line_total_amount)) / line.quantity_ordered).quantize(Decimal(".01"))
    fake_gateway(monkeypatch, price=str(original_amount / 2), posted=False)
    case = client.post(f"/orders/{order.id}/mark-pending", json=request(line)).json()
    assert decide(client, order, case, outcome="swap", replacement="replacement-1").status_code == 200
    before = client.get(f"/orders/{order.id}").json()["resolution_history"][0]
    assert before["items"][0]["name"] == original_name
    assert Decimal(before["items"][0]["original_amount"]) == original_amount
    assert before["items"][0]["replacement_name"] == "Different brand replacement"
    assert Decimal(before["items"][0]["replacement_amount"]) == original_amount / 2
    assert Decimal(before["refund_confirmed_amount"]) == 0
    _login(client, "finance@buybetter.ng")
    assert client.post(f"/orders/{order.id}/stock-resolutions/approve", json={"note": "Approved cheaper replacement"}).status_code == 200
    assert client.post(f"/orders/{order.id}/stock-resolutions/execute").status_code == 200
    second = ResolutionCase(order_operation_id=order.id, resolution_type="refund_review", resolution_stage="pre_handover", current_status="requested",
        request_source="customer_service", request_channel="phone", decision_json={"refund_due": "1.00"})
    db.add(second); db.commit()
    detail = client.get(f"/orders/{order.id}").json()
    histories = {item["id"]: item for item in detail["resolution_history"]}
    completed = histories[case["id"]]
    assert Decimal(completed["refund_confirmed_amount"]) == original_amount / 2
    assert completed["items"] == before["items"]  # Original and replacement snapshots survive line replacement.
    assert Decimal(histories[str(second.id)]["refund_confirmed_amount"]) == 0
    assert Decimal(detail["refund_summary"]["confirmed_amount"]) > 0
