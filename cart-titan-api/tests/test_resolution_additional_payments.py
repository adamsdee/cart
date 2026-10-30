from datetime import UTC,datetime,timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import select
from app.models import ResolutionFinancialReceipt,ResolutionEvent
from app.services import resolution_gateway as gateway
from app.services.order_financials import refund_summary
from test_api_workflow import _login
from test_stock_resolutions import stock_order,request,decide,fake_gateway

RECEIPT=b'%PDF-1.7\nLOCAL additional customer payment evidence\n'


def prepare(stock_order,monkeypatch,*,approve=True):
    db,order,line,client=stock_order;calls=fake_gateway(monkeypatch,posted=False,price='5000.00')
    case=client.post(f'/orders/{order.id}/mark-pending',json=request(line)).json()
    chosen=decide(client,order,case,'swap','DIFFERENT-BRAND')
    assert chosen.status_code==200,chosen.text
    _login(client,'finance@buybetter.ng')
    if approve:
        assert client.post(f'/orders/{order.id}/stock-resolutions/approve',json={'note':'Approve customer-agreed price difference'}).status_code==200
    data={'bank_name':'Test Bank','transaction_reference':str(uuid4()),'amount':chosen.json()['decision']['additional_payment_due'],
        'currency':'NGN','paid_at':datetime.now(UTC).isoformat(),'confirmed':'true','decision_hash':chosen.json()['decision']['decision_hash']}
    return db,order,client,chosen.json(),data,calls


def upload(client,order,data,*,path='additional-payment-received'):
    return client.post(f'/orders/{order.id}/stock-resolutions/{path}',data=data,
        files={'receipt_file':('additional-payment.pdf',RECEIPT,'application/pdf')})


def test_extra_receipt_is_not_refund_and_does_not_resume_until_native_ack(stock_order,monkeypatch):
    db,order,client,chosen,data,calls=prepare(stock_order,monkeypatch)
    first=client.post(f'/orders/{order.id}/stock-resolutions/execute',json={})
    assert first.status_code==200 and first.json()['status']=='awaiting_payment'
    paid=upload(client,order,data)
    assert paid.status_code==200,paid.text
    proof=paid.json()['additional_payment_confirmation']
    assert proof['purpose']=='additional_payment' and proof['source']=='finance_manual'
    assert paid.json()['refund_confirmation'] is None and paid.json()['status']=='awaiting_payment'
    detail=client.get(f'/orders/{order.id}').json()
    assert detail['current_status']=='needs_resolution'
    summary=detail['refund_summary']
    assert summary['status']=='none' and Decimal(summary['confirmed_amount'])==0
    assert summary['additional_payment']['status']=='received'
    assert Decimal(summary['additional_payment']['confirmed_amount'])==Decimal(data['amount'])
    assert client.get(f'/orders/{order.id}/stock-resolutions/financial-receipts/{proof["id"]}').content==RECEIPT
    assert upload(client,order,data).json()['additional_payment_confirmation']==proof
    assert len(list(db.scalars(select(ResolutionFinancialReceipt))))==1
    assert len(list(db.scalars(select(ResolutionEvent).where(ResolutionEvent.event_type=='additional_payment_received_confirmed_by_finance'))))==1
    done=client.post(f'/orders/{order.id}/stock-resolutions/execute',json={})
    assert done.status_code==200,done.text
    assert done.json()['status']=='closed'
    assert calls[0]['execution_id']==calls[1]['execution_id'] and len(calls)==2
    again=client.post(f'/orders/{order.id}/stock-resolutions/execute',json={})
    assert again.status_code==200 and again.json()['status']=='closed' and len(calls)==2
    assert Decimal(client.get(f'/orders/{order.id}').json()['refund_summary']['additional_payment']['confirmed_amount'])==Decimal(data['amount'])


def test_extra_confirmation_requires_finance_approval_exact_amount_currency_and_direction(stock_order,monkeypatch):
    db,order,client,chosen,data,calls=prepare(stock_order,monkeypatch,approve=False)
    assert upload(client,order,data).status_code==409
    client.post(f'/orders/{order.id}/stock-resolutions/approve',json={'note':'Finance approves the exact amount'}).raise_for_status()
    for change in ({'amount':'1.00'},{'currency':'USD'},{'confirmed':'false'},{'decision_hash':'a'*64}):
        assert upload(client,order,{**data,**change}).status_code in {409,422}
    assert upload(client,order,data,path='refund-paid').status_code==409
    _login(client,'cs@buybetter.ng')
    assert upload(client,order,data).status_code==403
    assert db.scalar(select(ResolutionFinancialReceipt.id)) is None


def test_extra_finance_evidence_stays_private_and_cannot_be_discarded(stock_order,monkeypatch):
    db,order,client,chosen,data,calls=prepare(stock_order,monkeypatch)
    paid=upload(client,order,data)
    assert paid.status_code==200,paid.text
    proof=paid.json()['additional_payment_confirmation']
    _login(client,'cs@buybetter.ng')
    visible=client.get(f'/orders/{order.id}/stock-resolutions').json()['items'][0]
    assert 'additional_payment_confirmation' not in visible and visible['financial_confirmation_recorded'] is True
    assert client.get(f'/orders/{order.id}/stock-resolutions/financial-receipts/{proof["id"]}').status_code==403
    rejected=client.post(f'/orders/{order.id}/stock-resolutions/abandon-decision',json={
        'request_id':str(uuid4()),'decision_hash':chosen['decision']['decision_hash'],'note':'Try a different product'})
    assert rejected.status_code==409


def test_unbound_extra_ack_cannot_close_even_after_finance_confirmed_receipt(stock_order,monkeypatch):
    db,order,client,chosen,data,calls=prepare(stock_order,monkeypatch)
    assert upload(client,order,data).status_code==200
    original=gateway.execute
    def wrong(payload):
        result=original(payload);result['payment']['additional_payment_evidence_id']=str(uuid4());return result
    monkeypatch.setattr(gateway,'execute',wrong)
    assert client.post(f'/orders/{order.id}/stock-resolutions/execute',json={}).status_code==409
    db.refresh(order);assert order.current_status=='needs_resolution'


def context_for_decisions(decisions,captured):
    now=datetime.now(UTC);cases=[];receipts=[]
    for index,(original,refund,extra) in enumerate(decisions):
        case_id=uuid4();key=str(index)*64
        case=SimpleNamespace(id=case_id,created_at=now+timedelta(seconds=index),current_status='closed',financial_effect_mode=None,
            decision_json={'decision_hash':key,'original_total':str(original),'refund_due':str(refund),'additional_payment_due':str(extra)})
        cases.append(case)
        purpose='refund' if refund else 'additional_payment'
        if refund or extra:
            receipts.append(SimpleNamespace(id=uuid4(),resolution_case_id=case_id,purpose=purpose,decision_hash=key,
                currency='NGN',amount=Decimal(refund or extra),confirmed_by='finance@example.test'))
    return SimpleNamespace(operation=SimpleNamespace(currency_code='NGN',current_status='delivered',refund_source_snapshot={}),
        resolutions=cases,financial_receipts=receipts,resolution_effects=[],payment_snapshots=[SimpleNamespace(amount_captured=captured)])


def test_full_refund_after_partial_refund_then_topup_uses_all_received_money_once():
    context=context_for_decisions([(15000,5000,0),(10000,0,3000),(13000,13000,0)],15000)
    result=refund_summary(context)
    assert result['status']=='fully_refunded' and Decimal(result['confirmed_amount'])==18000
    assert Decimal(result['additional_payment']['confirmed_amount'])==3000


def test_later_order_totals_do_not_count_the_same_extra_payment_twice():
    context=context_for_decisions([(15000,0,5000),(20000,20000,0)],20000)
    result=refund_summary(context)
    assert result['status']=='fully_refunded' and Decimal(result['confirmed_amount'])==20000
    assert Decimal(result['additional_payment']['confirmed_amount'])==5000



def test_finance_review_membership_and_count_include_the_open_payment_case(stock_order,monkeypatch):
    db,order,client,chosen,data,calls=prepare(stock_order,monkeypatch)
    result=client.get('/orders?bucket=finance_review')
    assert result.status_code==200,result.text
    queue=result.json()
    assert str(order.id) in [row['id'] for row in queue['items']]
    assert next(row['count'] for row in queue['buckets'] if row['key']=='finance_review')==queue['total']
    assert upload(client,order,data).status_code==200
    assert str(order.id) in [row['id'] for row in client.get('/orders?bucket=finance_review').json()['items']]
