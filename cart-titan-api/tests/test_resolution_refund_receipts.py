from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select

from app.models import ResolutionCase, ResolutionFinancialReceipt, ResolutionEvent
from app.services import resolution_gateway as gateway
from test_api_workflow import _login
from test_stock_resolutions import stock_order, request, fake_gateway, decide

RECEIPT=b'%PDF-1.7\nLocal refund transfer evidence only\n'


def prepare(stock_order,monkeypatch,approve=True):
    db,order,line,client=stock_order
    fake_gateway(monkeypatch,posted=False)
    case=client.post(f'/orders/{order.id}/mark-pending',json=request(line)).json()
    chosen=decide(client,order,case)
    assert chosen.status_code==200,chosen.text
    _login(client,'finance@buybetter.ng')
    if approve:
        assert client.post(f'/orders/{order.id}/stock-resolutions/approve',json={'note':'Finance approves the refund request'}).status_code==200
    data={'bank_name':'Test Bank','transaction_reference':str(uuid4()),'amount':chosen.json()['decision']['refund_due'],
        'currency':order.currency_code,'paid_at':datetime.now(UTC).isoformat(),'confirmed':'true','decision_hash':chosen.json()['decision']['decision_hash']}
    return db,order,client,case,data


def upload(client,order,data,body=RECEIPT):
    return client.post(f'/orders/{order.id}/stock-resolutions/refund-paid',data=data,
        files={'receipt_file':('transfer.pdf',body,'application/pdf')})


def test_separate_finance_confirmation_is_private_and_does_not_resume_fulfilment(stock_order,monkeypatch):
    db,order,client,case,data=prepare(stock_order,monkeypatch)
    result=upload(client,order,data)
    assert result.status_code==200,result.text
    proof=result.json()['refund_confirmation']
    assert proof['source']=='finance_manual' and proof['confirmed_by']=='finance@buybetter.ng'
    assert result.json()['status']=='approved'
    db.refresh(order);assert order.current_status=='needs_resolution'
    from app.repositories.operations import get_order_operation_context
    from app.services.order_financials import refund_summary
    financial=refund_summary(get_order_operation_context(db,order.id))
    assert financial['confirmed_amount']==data['amount'] and financial['pending_amount']=='0'
    assert financial['confirmation_sources']==['finance_manual']
    download=client.get(f'/orders/{order.id}/stock-resolutions/refund-receipts/{proof["id"]}')
    assert download.status_code==200 and download.content==RECEIPT
    assert 'no-store' in download.headers['cache-control'] and 'public' not in download.headers['cache-control']
    assert download.headers['x-content-type-options']=='nosniff'
    _login(client,'cs@buybetter.ng')
    assert client.get(f'/orders/{order.id}/stock-resolutions/refund-receipts/{proof["id"]}').status_code==403
    assert 'refund_confirmation' not in client.get(f'/orders/{order.id}/stock-resolutions').json()['items'][0]
    assert upload(client,order,data).status_code==403


def test_unapproved_or_wrong_amount_cannot_record_paid_refund(stock_order,monkeypatch):
    db,order,client,case,data=prepare(stock_order,monkeypatch,approve=False)
    assert upload(client,order,data).status_code==409
    client.post(f'/orders/{order.id}/stock-resolutions/approve',json={'note':'Approved refund'}).raise_for_status()
    for changes in ({'amount':'1.00'},{'currency':'USD'},{'confirmed':'false'}):
        assert upload(client,order,{**data,**changes}).status_code in {409,422}
    assert upload(client,order,data,b'<script>not a receipt</script>').status_code==415
    assert db.scalar(select(ResolutionFinancialReceipt.id)) is None


def test_retry_keeps_original_evidence_and_changed_or_reused_transfer_is_rejected(stock_order,monkeypatch):
    db,order,client,case,data=prepare(stock_order,monkeypatch)
    first=upload(client,order,data)
    assert first.status_code==200,first.text
    again=upload(client,order,data)
    assert again.status_code==200 and again.json()['refund_confirmation']==first.json()['refund_confirmation']
    assert len(list(db.scalars(select(ResolutionFinancialReceipt))))==1
    assert len(list(db.scalars(select(ResolutionEvent).where(ResolutionEvent.event_type=='refund_paid_confirmed_by_finance'))))==1
    assert upload(client,order,{**data,'transaction_reference':'changed'}).status_code==409
    previous=db.get(ResolutionCase,UUID(case['id']));previous.current_status='closed'
    new=ResolutionCase(order_operation_id=order.id,resolution_type='stock_exception',resolution_stage='pre_handover',
        current_status='approved',request_source='warehouse',request_channel='operator',requires_approval=True,
        approved_by_actor_ref='finance@buybetter.ng',approved_at=datetime.now(UTC),decision_json=previous.decision_json)
    db.add(new);db.commit()
    assert upload(client,order,data).status_code==409


def test_manual_refund_acknowledgement_requires_the_recorded_receipt(stock_order,monkeypatch):
    db,order,client,case,data=prepare(stock_order,monkeypatch)
    def execute(payload):
        decision=payload['decision']
        proof=payload.get('financial_confirmation') or {}
        return {'execution_id':payload['execution_id'],'decision_hash':decision['decision_hash'],'status':'completed',
            'currency':order.currency_code,'final_total':decision['final_total'],'source_lines_confirmed':True,'native':{'confirmed':True},
            'payment':{'refund_verified':False,'refund_confirmation_source':'finance_manual',
                'refund_evidence_id':proof.get('id') or str(uuid4()),'refund_reference':data['transaction_reference'],
                'refund_receipt_sha256':proof.get('receipt_sha256') or 'a'*64,'refund_amount':decision['refund_due']}}
    monkeypatch.setattr(gateway,'execute',execute)
    monkeypatch.setattr(gateway,'receipt',lambda identity:{'execution_id':identity,'status':'pending','retry_safe':True})
    assert client.post(f'/orders/{order.id}/stock-resolutions/execute',json={}).status_code==409
    db.refresh(order);assert order.current_status=='needs_resolution'
    assert upload(client,order,data).status_code==200
    response=client.post(f'/orders/{order.id}/stock-resolutions/execute',json={})
    assert response.status_code==200,response.text
    assert response.json()['status']=='closed'
    db.refresh(order);assert order.current_status=='ready_to_pack'
