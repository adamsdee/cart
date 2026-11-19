import io
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4
import pytest
from sqlalchemy import select
from app.models import FulfillmentProof, FulfillmentEvent, ProviderAssignment, HandoverRecord
from app.config import RuntimeSettings
from app.services.auth_bootstrap import bootstrap_auth
from test_api_workflow import _build_session, _seed_foundation, _client_with_seed, _login


def setup(db):
    order = _seed_foundation(db)
    order.current_status = 'in_progress'
    assignment = ProviderAssignment(order_operation_id=order.id, provider_code='fez', provider_mode='sheet_update', assignment_status='assigned', assigned_by='dispatch@buybetter.ng')
    db.add(assignment)
    db.add(HandoverRecord(order_operation_id=order.id, handover_mode='provider_dispatch', handover_party_type='provider', handover_party_ref='fez', handover_status='completed', handed_over_by='dispatch@buybetter.ng'))
    bootstrap_auth(db, settings=RuntimeSettings(bootstrap_users_json=json.dumps([dict(email='provider@example.invalid', name='Provider', password='secret', role_codes=['provider_user'], provider_code='fez'), dict(email='other@example.invalid', name='Other', password='secret', role_codes=['provider_user'], provider_code='island_only')])))
    db.commit()
    return order, assignment


def data(assignment, **values):
    return dict(request_id=str(uuid4()), expected_assignment_id=str(assignment.id), **values)


def test_blank_fields_are_noop_and_text_after_completion_keeps_milestones():
    with _build_session() as db:
        order, assignment = setup(db)
        client = _client_with_seed(db); _login(client, 'dispatch@buybetter.ng')
        url = f'/orders/{order.id}/delivery-details'
        assert client.post(url, data=data(assignment)).json()['status'] == 'no_change'
        assert not db.scalars(select(FulfillmentProof)).all()
        order.current_status = 'delivered'; db.commit()
        milestone = order.latest_operational_event_at
        payload = data(assignment, rider_name='Example rider', recipient='Example recipient')
        result = client.post(url, data=payload)
        assert result.status_code == 200, result.text
        assert client.post(url, data=payload).json()['status'] == 'no_change'
        changed = client.post(url, data={**payload, 'recipient':'Different'})
        assert changed.status_code == 409
        db.refresh(order)
        assert order.current_status == 'delivered' and order.latest_operational_event_at == milestone
        assert len(db.scalars(select(FulfillmentProof)).all()) == 1
        assert len(db.scalars(select(FulfillmentEvent)).all()) == 1
        row = client.get(url).json()['items'][0]
        assert row['recipient'] == 'Example recipient' and row['current_attempt']


def test_provider_shared_record_and_attempt_permissions():
    with _build_session() as db:
        order, assignment = setup(db)
        client = _client_with_seed(db); _login(client, 'provider@example.invalid')
        url = f'/orders/{order.id}/delivery-details'
        payload = data(assignment, rider_name='Provider rider')
        assert client.post(url, data=payload).status_code == 200
        assert client.get(url).json()['items'][0]['rider_name'] == 'Provider rider'
        _login(client, 'dispatch@buybetter.ng')
        assert client.get(url).json()['items'][0]['rider_name'] == 'Provider rider'
        newer = ProviderAssignment(order_operation_id=order.id, provider_code='island_only', provider_mode='sheet_update', assignment_status='assigned', assigned_by='dispatch@buybetter.ng', assigned_at=datetime.now(UTC)+timedelta(seconds=1))
        db.add(newer); db.commit()
        assert client.post(url, data=data(assignment, note='Stale screen')).status_code == 409
        _login(client, 'provider@example.invalid')
        assert client.get(url).status_code == 403
        assert client.post(url, data=data(assignment, note='Old provider')).status_code == 403
        _login(client, 'other@example.invalid')
        assert client.get(url).json()['items'] == []
        _login(client, 'processor@buybetter.ng')
        assert client.post(url, data=data(newer, note='No capture role')).status_code == 403


def test_file_validation_private_storage_and_protected_download(monkeypatch):
    objects = {}; puts = []
    class Storage:
        def put_object(self, **kw): puts.append(kw); objects[kw['Key']] = kw['Body']
        def get_object(self, **kw): return {'Body':io.BytesIO(objects[kw['Key']])}
        def delete_object(self, **kw): objects.pop(kw['Key'],None)
    storage = Storage()
    monkeypatch.setattr('app.services.delivery_evidence.get_settings', lambda: SimpleNamespace(object_storage_prefix='test', object_storage_bucket='test'))
    monkeypatch.setattr('app.services.delivery_evidence._ensure_storage_is_configured', lambda _: None)
    monkeypatch.setattr('app.services.delivery_evidence._build_object_storage_client', lambda _: storage)
    with _build_session() as db:
        order, assignment = setup(db)
        client = _client_with_seed(db); _login(client, 'tracker@buybetter.ng')
        url = f'/orders/{order.id}/delivery-details'
        assert client.post(url, data=data(assignment), files={'attachment':('bad.png',b'<script>wrong</script>','image/png')}).status_code == 415
        payload = b'%PDF-1.7\nTest attachment\n'
        values = data(assignment)
        result = client.post(url, data=values, files={'attachment':('receipt.pdf',payload,'application/pdf')})
        assert result.status_code == 200, result.text
        assert client.post(url, data=values, files={'attachment':('receipt.pdf',payload,'application/pdf')}).json()['status'] == 'no_change'
        assert len(puts) == 1 and puts[0]['ACL'] == 'private'
        row = client.get(url).json()['items'][0]
        assert 'storage_key' not in row and row['has_attachment']
        download_url = f'{url}/{row["id"]}/attachment'
        assert client.get(download_url).content == payload
        assert client.get(download_url).headers['content-disposition'] == 'attachment'
        _login(client, 'other@example.invalid')
        assert client.get(download_url).status_code == 403


def test_provider_completion_is_possible_with_all_new_fields_absent(monkeypatch):
    monkeypatch.setattr('app.services.operations.request_order_feedback_notification', lambda *a, **kw: None)
    with _build_session() as db:
        order, assignment = setup(db)
        client = _client_with_seed(db); _login(client, 'provider@example.invalid')
        response = client.post(f'/provider-workspace/orders/{order.id}/status-update', json={'provider_status_code':'delivered'})
        assert response.status_code == 200, response.text
        assert not db.scalars(select(FulfillmentProof)).all()
        db.refresh(order); assert order.current_status == 'delivered'
        # Recent completion stays visible for optional evidence added later.
        assert client.get('/provider-workspace/orders').json()['items'][0]['id'] == str(order.id)


def test_optional_evidence_on_completed_order_does_not_allow_provider_to_reopen_it():
    with _build_session() as db:
        order, assignment = setup(db)
        order.current_status = 'delivered'; db.commit()
        client = _client_with_seed(db); _login(client, 'provider@example.invalid')
        response = client.post(f'/provider-workspace/orders/{order.id}/status-update', json={'provider_status_code':'customer_unavailable'})
        assert response.status_code == 409
        db.refresh(order); assert order.current_status == 'delivered'
