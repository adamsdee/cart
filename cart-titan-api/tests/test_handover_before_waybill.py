from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.models.operations import FulfillmentEvent, FulfillmentRoute, HandoverRecord, Provider, ProviderAssignment
from test_api_workflow import _build_session, _client_with_seed, _login, _seed_foundation
from test_bulk_workflow import _act, _eligibility


@pytest.mark.parametrize('reference', [None, '', '   '])
@pytest.mark.parametrize('provider_code', ['fez', 'island_only'])
def test_interstate_handover_without_reference_then_waybill_and_replay(monkeypatch, reference, provider_code):
    notifications = []
    monkeypatch.setattr('app.services.operations._emit_fulfillment_notification_to_ymir', lambda **kw: notifications.append(kw['event_type']))
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = 'ready'
        order.coverage_code = 'interstate'
        order.state_code = 'AB'
        db.get(Provider, provider_code).coverage_codes = ['interstate']
        db.commit()
        client = _client_with_seed(db)
        _login(client, 'ops@buybetter.ng')
        assert _act(client, order, 'assign', provider_code=provider_code).status_code == 200
        assignment = db.scalar(select(ProviderAssignment))
        assignment_id = assignment.id
        assert assignment.provider_reference is None
        item = _eligibility(client, order)
        payload = {'request_id': str(uuid4()), 'expected_version': item['version']}
        if reference is not None:
            payload['handover_reference'] = reference
        url = f'/workflow/{order.id}/actions/handover'
        first = client.post(url, json=payload)
        assert first.status_code == 200, first.text
        assert client.post(url, json=payload).json()['outcome'] == 'no_change'
        db.refresh(order)
        db.refresh(assignment)
        assert order.current_status == 'in_progress'
        assert assignment.id == assignment_id and assignment.provider_reference is None
        handovers = db.scalars(select(HandoverRecord)).all()
        assert len(handovers) == 1 and handovers[0].handover_party_ref == provider_code
        original_handover = {c.name: getattr(handovers[0], c.name) for c in HandoverRecord.__table__.columns}
        assert notifications == ['delivery_dispatched']
        saved = client.post(f'/deliveries/{order.id}/waybill', json={
            'assignment_id': str(assignment_id), 'reference': 'WB-LATER-123', 'expected_reference': None,
        })
        assert saved.status_code == 200, saved.text
        db.refresh(order)
        db.refresh(assignment)
        assert order.current_status == 'in_progress'
        assert assignment.id == assignment_id and assignment.provider_reference == 'WB-LATER-123'
        assert {c.name: getattr(handovers[0], c.name) for c in HandoverRecord.__table__.columns} == original_handover
        assert len(db.scalars(select(HandoverRecord)).all()) == 1
        assert len(db.scalars(select(FulfillmentEvent).where(FulfillmentEvent.event_type == 'waybill_recorded')).all()) == 1
        assert client.post(url, json=payload).json()['outcome'] == 'no_change'
        assert notifications == ['delivery_dispatched']


@pytest.mark.parametrize('case', ['unassigned', 'held', 'pickup', 'inactive_provider', 'stale', 'forbidden'])
def test_blank_reference_does_not_bypass_handover_guards(monkeypatch, case):
    monkeypatch.setattr('app.services.operations._emit_fulfillment_notification_to_ymir', lambda **kw: pytest.fail('Blocked handover emitted a notification'))
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = 'ready'
        db.commit()
        client = _client_with_seed(db)
        _login(client, 'ops@buybetter.ng')
        if case != 'unassigned':
            assert _act(client, order, 'assign', provider_code='fez').status_code == 200
        item = _eligibility(client, order)
        if case == 'held':
            order.is_actionable = False
        elif case == 'pickup':
            db.add(FulfillmentRoute(route_code='test_pickup', route_name='Pickup', handover_mode='pickup', provider_fulfillment_method_code='store_pickup'))
            order.route_code = 'test_pickup'
        elif case == 'inactive_provider':
            db.get(Provider, 'fez').is_active = False
        elif case == 'stale':
            order.latest_operational_event_at = datetime.now(UTC) + timedelta(seconds=1)
        elif case == 'forbidden':
            _login(client, 'processor@buybetter.ng')
        db.commit()
        response = client.post(f'/workflow/{order.id}/actions/handover', json={
            'request_id': str(uuid4()), 'expected_version': item['version'],
        })
        assert response.status_code == (403 if case == 'forbidden' else 409), response.text
        db.refresh(order)
        assert order.current_status == 'ready'
        assert not db.scalars(select(HandoverRecord)).all()
