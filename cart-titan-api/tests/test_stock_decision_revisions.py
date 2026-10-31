from uuid import UUID, uuid4

from sqlalchemy import select

from app.models import ResolutionExecutionEffect
from app.services import resolution_gateway as gateway
from test_api_workflow import _login
from test_native_replacement_reservations import stock_order, prepare


def saved(stock_order,monkeypatch):
    db,order,client,case,payload,receipt=prepare(stock_order,monkeypatch)
    monkeypatch.setattr(gateway,'reserve',receipt)
    chosen=client.post(f'/orders/{order.id}/stock-resolutions/decision',json=payload)
    assert chosen.status_code==200,chosen.text
    body={'request_id':str(uuid4()),'decision_hash':chosen.json()['decision']['decision_hash'],
        'note':'Customer now prefers a different replacement'}
    def released(command):
        return {'status':'released','reservation_id':command['reservation_id'],'decision_hash':command['decision']['decision_hash'],
            'native_released_confirmed':True,'storefront_released_confirmed':True,'publication_confirmed':True}
    return db,order,client,case,payload,body,released


def test_release_archives_agreement_before_allowing_new_decision_and_keeps_order_paused(stock_order,monkeypatch):
    db,order,client,case,payload,body,released=saved(stock_order,monkeypatch)
    calls=[]
    monkeypatch.setattr(gateway,'release',lambda command:(calls.append(command) or released(command)))
    response=client.post(f'/orders/{order.id}/stock-resolutions/abandon-decision',json=body)
    assert response.status_code==200,response.text
    assert response.json()['status']=='requested' and response.json()['decision'] is None
    archive=db.scalar(select(ResolutionExecutionEffect).where(ResolutionExecutionEffect.effect_type=='stock_decision_archive'))
    assert archive.request_payload_json['decision']['decision_hash']==body['decision_hash']
    assert archive.request_payload_json['reason']==body['note']
    db.refresh(order);assert order.current_status=='needs_resolution'
    assert client.post(f'/orders/{order.id}/stock-resolutions/abandon-decision',json=body).status_code==200
    assert len(calls)==1
    fresh=client.post(f'/orders/{order.id}/stock-resolutions/decision',json=payload)
    assert fresh.status_code==200,fresh.text
    assert fresh.json()['decision']['decision_hash']!=body['decision_hash']
    # A retry of the OLD abandon cannot discard the new agreement.
    client.post(f'/orders/{order.id}/stock-resolutions/abandon-decision',json=body).raise_for_status()
    assert client.get(f'/orders/{order.id}/stock-resolutions').json()['items'][0]['decision']['decision_hash']==fresh.json()['decision']['decision_hash']


def test_pending_publication_preserves_old_agreement_and_reuses_release_identity(stock_order,monkeypatch):
    db,order,client,case,payload,body,released=saved(stock_order,monkeypatch)
    calls=[]
    monkeypatch.setattr(gateway,'release',lambda command:(calls.append(command) or {**released(command),'status':'release_pending','publication_confirmed':False}))
    first=client.post(f'/orders/{order.id}/stock-resolutions/abandon-decision',json=body)
    assert first.status_code==200 and first.json()['status']=='stock_release_review'
    assert first.json()['decision']['decision_hash']==body['decision_hash']
    assert client.post(f'/orders/{order.id}/stock-resolutions/decision',json=payload).status_code==409
    monkeypatch.setattr(gateway,'release',lambda command:(calls.append(command) or released(command)))
    response=client.post(f'/orders/{order.id}/stock-resolutions/release-stock',json={})
    assert response.status_code==200 and response.json()['decision'] is None
    assert calls[0]==calls[1]


def test_finance_only_role_cannot_discard_customer_agreement(stock_order,monkeypatch):
    db,order,client,case,payload,body,released=saved(stock_order,monkeypatch)
    _login(client,'finance@buybetter.ng')
    assert client.post(f'/orders/{order.id}/stock-resolutions/abandon-decision',json=body).status_code==403
