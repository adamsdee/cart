from decimal import Decimal

import pytest

from app.models import Provider
from test_api_workflow import _build_session, _seed_foundation, _client_with_seed, _login
from test_bulk_workflow import _eligibility, _act


@pytest.mark.parametrize('bulk', [False, True])
def test_service_and_area_matching_do_not_block_assignment_or_handover(bulk, monkeypatch):
    monkeypatch.setattr('app.services.operations._emit_fulfillment_notification_to_ymir', lambda **kw: None)
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = 'ready'
        order.service_level_code = 'same_day'
        order.coverage_code = 'interstate'  # Exact reported contradictory combination.
        db.commit()
        client = _client_with_seed(db)
        _login(client, 'dispatch@buybetter.ng')
        options = client.get(f'/deliveries/{order.id}/assignment-options').json()['items']
        assert {p['provider_code'] for p in options} == {'fez', 'island_only'}
        assert all(p['matches_order'] is False for p in options)
        assert client.get(f'/deliveries/{order.id}/assignment-options?matching_only=true').json()['items'] == []
        item = _eligibility(client, order)
        assert item['actions']['assign'] is None
        assert {p['code'] for p in item['providers']} == {'fez', 'island_only'}
        assert all(p['matches_order'] is False for p in item['providers'])
        assert item['actions']['handover'] == 'Assign a provider first'
        if bulk:
            assigned = _act(client, order, 'assign', provider_code='island_only')
        else:
            assigned = client.post(f'/deliveries/{order.id}/assign-provider', json={'provider_code': 'island_only'})
        assert assigned.status_code == 200, assigned.text
        assert _eligibility(client, order)['actions']['handover'] is None
        if bulk:
            handed_over = _act(client, order, 'handover', handover_reference='Driver accepted test package')
        else:
            handed_over = client.post(f'/deliveries/{order.id}/handover', json={
                'handover_mode': 'provider_dispatch', 'handover_party_type': 'provider',
                'handover_party_ref': 'Driver accepted test package',
            })
        assert handed_over.status_code == 200, handed_over.text
        db.refresh(order)
        assert order.current_status == 'in_progress'
        assert order.service_level_code == 'same_day'
        assert order.checkout_delivery_charge_amount == Decimal('2500.00')


@pytest.mark.parametrize('blocked', ['inactive', 'unapproved', 'incomplete', 'pickup_only', 'api_unconfigured'])
def test_optional_matching_preserves_provider_safeguards(blocked, monkeypatch):
    monkeypatch.setattr('app.services.operations._emit_fulfillment_notification_to_ymir', lambda **kw: None)
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = 'ready'
        provider = db.get(Provider, 'island_only')
        if blocked == 'inactive':
            provider.is_active = False
        elif blocked == 'unapproved':
            provider.approval_status = 'draft'
        elif blocked == 'incomplete':
            provider.contact_name = None
        elif blocked == 'pickup_only':
            provider.fulfillment_method_codes = ['provider_pickup']
        else:
            provider.delivery_integration_mode = 'api'
            provider.delivery_integration_configured = False
        db.commit()
        client = _client_with_seed(db)
        _login(client, 'dispatch@buybetter.ng')
        assert 'island_only' not in {p['provider_code'] for p in client.get(f'/deliveries/{order.id}/assignment-options').json()['items']}
        assert 'island_only' not in {p['code'] for p in _eligibility(client, order)['providers']}
        assert _act(client, order, 'assign', provider_code='island_only').status_code == 409
        assert client.post(f'/deliveries/{order.id}/assign-provider', json={'provider_code': 'island_only'}).status_code == 409


def test_matching_filter_keeps_matching_providers_and_does_not_change_saved_capabilities():
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = 'ready'
        db.commit()
        client = _client_with_seed(db)
        _login(client, 'dispatch@buybetter.ng')
        all_options = client.get(f'/deliveries/{order.id}/assignment-options').json()['items']
        assert {p['provider_code']: p['matches_order'] for p in all_options} == {'fez': True, 'island_only': False}
        matched = client.get(f'/deliveries/{order.id}/assignment-options?matching_only=true').json()['items']
        assert [p['provider_code'] for p in matched] == ['fez']
        assert db.get(Provider, 'island_only').coverage_codes == ['lagos_island']
