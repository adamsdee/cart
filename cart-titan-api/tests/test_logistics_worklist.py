"""Carrier worklists and waybills preserve the existing fulfillment workflow."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.main import app
from app.models import FulfillmentEvent, OrderOperation, ProviderAssignment
from test_api_workflow import _build_session, _seed_foundation, _client_with_seed, _login


@pytest.fixture
def workspace(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Carrier worklist and waybill changes must not call an external service")
    monkeypatch.setattr("httpx.post", forbidden)
    monkeypatch.setattr("httpx.get", forbidden)
    with _build_session() as db:
        first = _seed_foundation(db)
        first.current_status = "ready"
        first.placed_at = datetime(2026, 9, 15, 14, 30, tzinfo=UTC)
        second = OrderOperation(external_order_ref="WORKLIST-2", storefront_code="woocommerce", channel_code="ECOM",
            route_code="standard_delivery", current_status="ready", payment_state="cleared", is_actionable=True,
            customer_name_snapshot="Second customer", currency_code="NGN", order_total_amount=Decimal("5000"), placed_at=datetime(2026, 9, 16, tzinfo=UTC))
        db.add(second)
        db.flush()
        assignment = ProviderAssignment(order_operation_id=first.id, provider_code="fez", provider_mode="sheet_update",
            assignment_status="assigned", assigned_by="fixture", assigned_at=datetime(2026, 9, 15, tzinfo=UTC))
        db.add(assignment)
        db.commit()
        client = _client_with_seed(db)
        _login(client, "ops@buybetter.ng")
        yield db, client, first, second, assignment
    app.dependency_overrides.clear()


@pytest.mark.parametrize("path", ["/orders", "/deliveries"])
def test_provider_filter_is_applied_before_counts_and_pagination(workspace, path):
    db, client, first, second, assignment = workspace
    response = client.get(path, params={"bucket":"ready", "provider_filter":"fez", "limit":1})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert [x["id"] for x in body["items"]] == [str(first.id)]
    assert next(x for x in body["buckets"] if x["key"] == "ready")["count"] == 1
    assert body["items"][0]["placed_at"].startswith("2026-09-15T14:30")
    assert {x["key"] for x in body["provider_filters"]} >= {"unassigned", "fez"}
    empty_page = client.get(path, params={"bucket":"ready", "provider_filter":"fez", "offset":1}).json()
    assert empty_page["total"] == 1 and empty_page["items"] == []
    unassigned = client.get(path, params={"bucket":"ready", "provider_filter":"unassigned"}).json()
    assert [x["id"] for x in unassigned["items"]] == [str(second.id)]
    both = client.get(path, params={"bucket":"ready", "provider_filter":"fez,unassigned"}).json()
    assert both["total"] == 2


def test_carrier_filter_uses_current_assignment_not_previous_carrier(workspace):
    db, client, first, _, old = workspace
    db.add(ProviderAssignment(order_operation_id=first.id, provider_code="island_only", provider_mode="sheet_update",
        assignment_status="assigned", assigned_by="fixture", assigned_at=old.assigned_at + timedelta(days=1)))
    db.commit()
    assert client.get('/deliveries?bucket=ready&provider_filter=fez').json()['total'] == 0
    assert client.get('/deliveries?bucket=ready&provider_filter=island_only').json()['items'][0]['id'] == str(first.id)


def test_provider_filter_combines_with_destination_service_fulfillment_and_dates(workspace):
    _, client, first, _, _ = workspace
    filters = {"bucket": "ready", "provider_filter": "fez", "fulfillment": "delivery",
               "service_level": "standard", "route_filter": "lagos_mainland",
               "date_from": "2026-09-15", "date_to": "2026-09-15"}
    response = client.get("/deliveries", params=filters)
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [str(first.id)]
    for changed in [{"provider_filter": "unassigned"}, {"route_filter": "lagos_island"},
                    {"date_from": "2026-09-16", "date_to": "2026-09-16"}]:
        response = client.get("/deliveries", params={**filters, **changed})
        assert response.status_code == 200
        assert response.json()["total"] == 0


def test_waybill_save_replay_correct_and_search_preserve_order_facts(workspace):
    db, client, first, _, assignment = workspace
    before = (first.current_status, first.payment_state, first.order_total_amount, first.placed_at)
    url = f"/deliveries/{first.id}/waybill"
    payload = {"assignment_id":str(assignment.id), "reference":" WB-123 ", "expected_reference":None}
    for _ in range(2):
        response = client.post(url, json=payload)
        assert response.status_code == 200, response.text
    db.refresh(assignment)
    db.refresh(first)
    assert assignment.provider_reference == "WB-123"
    assert (first.current_status, first.payment_state, first.order_total_amount, first.placed_at) == before
    events = list(db.scalars(select(FulfillmentEvent).where(FulfillmentEvent.event_type == 'waybill_recorded')))
    assert len(events) == 1
    assert 'WB-123' in events[0].note and events[0].actor_ref == 'ops@buybetter.ng'
    found = client.get('/deliveries?bucket=ready&search=WB-123').json()
    assert [x['id'] for x in found['items']] == [str(first.id)]
    assert found['items'][0]['latest_provider_reference'] == 'WB-123'
    correction = {**payload, 'expected_reference':'WB-123', 'reference':'WB-124'}
    assert client.post(url, json=correction).status_code == 422
    correction['note'] = 'Corrected one mistyped digit from the carrier receipt'
    assert client.post(url, json=correction).status_code == 200
    assert client.post(url, json={**correction,'reference':'WB-125'}).status_code == 409


def test_waybill_rejects_other_assignment_blank_and_unauthorized_actor(workspace):
    db, client, first, second, assignment = workspace
    payload = {'assignment_id':str(assignment.id),'reference':'WB-1','expected_reference':None}
    assert client.post(f'/deliveries/{second.id}/waybill',json=payload).status_code == 409
    assert client.post(f'/deliveries/{first.id}/waybill',json={**payload,'reference':'   '}).status_code == 422
    _login(client,'processor@buybetter.ng')
    assert client.post(f'/deliveries/{first.id}/waybill',json=payload).status_code == 403
    db.refresh(assignment)
    assert assignment.provider_reference is None


def test_finance_worklist_filters_current_carrier_and_waybill(workspace):
    db, client, first, second, assignment = workspace
    assignment.provider_reference = "FINANCE-WB"
    db.commit()
    _login(client, "finance@buybetter.ng")
    for query in ("provider_filter=fez", "search=FINANCE-WB"):
        body = client.get(f"/orders?bucket=finance_all&{query}").json()
        assert body["total"] == 1
        assert body["items"][0]["id"] == str(first.id)
