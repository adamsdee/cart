from decimal import Decimal
from app.services import resolution_gateway as gateway
from test_stock_resolutions import stock_order,request
from test_api_workflow import _login


def test_customer_agrees_native_gross_paid_amount_and_stale_review_is_rejected(stock_order,monkeypatch):
    db,order,line,client=stock_order
    case=client.post(f'/orders/{order.id}/mark-pending',json=request(line)).json()
    line.line_total_amount=Decimal('20000');line.quantity_ordered=2;order.order_total_amount=Decimal('30000');db.commit()
    money={'version':'native-v2','original_total':str(order.order_total_amount),'currency':order.currency_code,
        'lines':[{'line_ref':'12','sku':line.sku,'quantity':2,'paid_total':'21500.00'}]}
    monkeypatch.setattr(gateway,'preview',lambda order:{'test_adapter':False,'posted_correction_required':False,
        'source_fingerprint':'native-source-v1','money_review':money})
    _login(client,'cs@buybetter.ng')
    quote=client.get(f'/orders/{order.id}/stock-resolutions/money-review')
    assert quote.status_code==200,quote.text
    assert quote.json()['items'][0]['original_paid_amount']=='10750.00'
    payload={'outcome':'resolve_items','customer_confirmed':True,'contact_channel':'phone','note':'Customer agreed to the full VAT-inclusive refund',
        'items':[{'resolution_item_id':case['items'][0]['id'],'outcome':'refund'}]}
    assert client.post(f'/orders/{order.id}/stock-resolutions/decision',json=payload).status_code==409
    response=client.post(f'/orders/{order.id}/stock-resolutions/decision',json={**payload,'money_review_version':'native-v2'})
    assert response.status_code==200,response.text
    assert response.json()['decision']['refund_due']=='10750.00'
    assert response.json()['decision']['items'][0]['original_amount']=='10750.00'


def test_non_cs_cannot_request_private_native_money_review(stock_order):
    db,order,line,client=stock_order
    client.post(f'/orders/{order.id}/mark-pending',json=request(line))
    _login(client,'qc@buybetter.ng')
    assert client.get(f'/orders/{order.id}/stock-resolutions/money-review').status_code==403
