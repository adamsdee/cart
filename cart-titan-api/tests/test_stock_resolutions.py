from uuid import uuid4
import pytest
from sqlalchemy import select
from app.main import app
from app.models import OrderOperationLine, ResolutionCase, ResolutionItem, PrintBatch, PrintBatchItem
from app.services import resolution_gateway as gateway
from test_api_workflow import _build_session, _seed_foundation, _client_with_seed, _login


@pytest.fixture
def stock_order():
    with _build_session() as db:
        order=_seed_foundation(db);order.current_status="ready_to_pack"
        batch=PrintBatch(batch_type="test_initial_print",printed_by="processor@buybetter.ng",document_count=1)
        db.add(batch);db.flush();db.add(PrintBatchItem(print_batch_id=batch.id,order_operation_id=order.id));db.commit()
        line=db.scalar(select(OrderOperationLine).where(OrderOperationLine.order_operation_id==order.id))
        client=_client_with_seed(db);_login(client,"processor@buybetter.ng")
        yield db,order,line,client
    app.dependency_overrides.clear()


def request(line,quantity=1):
    return {"reason":"product_unavailable","items":[{"order_line_id":str(line.id),"missing_quantity":quantity}],"note":"Checked shelf and overflow"}


def test_picker_reports_missing_product_once_and_is_blocked_until_explicit_recovery(stock_order):
    db,order,line,client=stock_order
    first=client.post(f"/orders/{order.id}/mark-pending",json=request(line))
    assert first.status_code==200,first.text
    repeated=client.post(f"/orders/{order.id}/mark-pending",json=request(line))
    assert repeated.status_code==200,repeated.text
    assert repeated.json()["id"]==first.json()["id"]
    assert db.query(ResolutionCase).count()==1
    assert db.query(ResolutionItem).count()==1
    assert client.post(f"/orders/{order.id}/mark-picked",json={}).status_code==409
    recovered=client.post(f"/orders/{order.id}/stock-resolutions/found-original",json={"note":"Original product found in overflow"})
    assert recovered.status_code==200,recovered.text
    db.refresh(order)
    assert order.current_status=="ready_to_pack"
    assert recovered.json()["status"]=="closed"


@pytest.mark.parametrize("quantity",[0,-1,10000])
def test_missing_quantity_is_validated(stock_order,quantity):
    _,order,line,client=stock_order
    assert client.post(f"/orders/{order.id}/mark-pending",json=request(line,quantity)).status_code==422


def test_another_orders_line_cannot_be_reported_missing(stock_order):
    _,order,line,client=stock_order
    payload=request(line);payload["items"][0]["order_line_id"]=str(uuid4())
    assert client.post(f"/orders/{order.id}/mark-pending",json=payload).status_code==422


def test_qc_cannot_open_or_recover_a_stock_case(stock_order):
    _,order,line,client=stock_order
    _login(client,"qc@buybetter.ng")
    assert client.post(f"/orders/{order.id}/mark-pending",json=request(line)).status_code==403
    assert client.post(f"/orders/{order.id}/stock-resolutions/found-original",json={"note":"Found"}).status_code==403


def fake_gateway(monkeypatch,*,price='4500.00',posted=True,first_status='completed'):
    monkeypatch.setattr(gateway,'preview',lambda order:{'posted_correction_required':posted,'source_fingerprint':'native-version-1'})
    monkeypatch.setattr(gateway,'product',lambda ref, **context:{'product_ref':ref,'sku':'NEW-SKU','name':'Different brand replacement','unit_price':price,'currency':'NGN','available_quantity':10})
    calls=[]
    def completed(payload,status='completed'):
        d=payload['decision']
        result={'execution_id':payload['execution_id'],'decision_hash':d['decision_hash'],'status':status,
            'final_total':d['final_total'],'currency':'NGN','source_lines_confirmed':True,
            'native':{'confirmed':True,'corrective_record_refs':['LOCAL-CORRECTION-1']},
            'payment':{'additional_payment_verified':True,'additional_payment_reference':'LOCAL-EXTRA',
                'additional_payment_amount':d['additional_payment_due'],'refund_verified':True,'refund_reference':'LOCAL-REFUND','refund_amount':d['refund_due']}}
        if float(d['additional_payment_due'])>0:
            proof=payload.get('financial_confirmation')
            if not proof:result.update(status='awaiting_payment',retry_safe=True)
            else:
                result['status']='completed'
                result['payment'].update(additional_payment_verified=False,additional_payment_confirmation_source='finance_manual',
                    additional_payment_evidence_id=proof['id'],additional_payment_reference=proof['reference'],
                    additional_payment_receipt_sha256=proof['receipt_sha256'])
        return result
    def execute(payload):calls.append(payload);return completed(payload,first_status)
    monkeypatch.setattr(gateway,'execute',execute)
    monkeypatch.setattr(gateway,'receipt',lambda id:completed(calls[0]))
    return calls


def decide(client,order,case,outcome='refund',replacement=None):
    _login(client,'cs@buybetter.ng')
    payload={'outcome':'resolve_items','customer_confirmed':True,'contact_channel':'phone','note':'Customer agreed by phone',
        'items':[{'resolution_item_id':case['items'][0]['id'],'outcome':outcome,'replacement_product_ref':replacement}]}
    return client.post(f'/orders/{order.id}/stock-resolutions/decision',json=payload)


def test_partial_refund_preserves_remaining_delivery_and_requires_finance(stock_order,monkeypatch):
    db,order,line,client=stock_order;calls=fake_gateway(monkeypatch)
    case=client.post(f'/orders/{order.id}/mark-pending',json=request(line)).json()
    chosen=decide(client,order,case)
    assert chosen.status_code==200,chosen.text
    assert chosen.json()['status']=='awaiting_finance'
    assert client.post(f'/orders/{order.id}/stock-resolutions/approve',json={'note':'Customer agrees'}).status_code==403
    assert client.post(f'/orders/{order.id}/stock-resolutions/found-original',json={'note':'Found later'}).status_code==403
    _login(client,'processor@buybetter.ng')
    assert client.post(f'/orders/{order.id}/stock-resolutions/found-original',json={'note':'Found later'}).status_code==409
    _login(client,'finance@buybetter.ng')
    assert client.post(f'/orders/{order.id}/stock-resolutions/approve',json={'note':'Approved correction and refund'}).status_code==200
    done=client.post(f'/orders/{order.id}/stock-resolutions/execute')
    assert done.status_code==200,done.text
    db.refresh(order);assert order.current_status=='ready_to_pack'
    assert db.scalar(select(OrderOperationLine.quantity_ordered).where(OrderOperationLine.order_operation_id==order.id))==1
    assert done.json()['decision']['refund_due']=='4000.00'
    repeat=client.post(f'/orders/{order.id}/stock-resolutions/execute')
    assert repeat.status_code==200
    assert len(calls)==1


def test_any_product_swap_waits_for_verified_extra_payment_and_reuses_receipt(stock_order,monkeypatch):
    db,order,line,client=stock_order;calls=fake_gateway(monkeypatch,first_status='awaiting_payment')
    case=client.post(f'/orders/{order.id}/mark-pending',json=request(line)).json()
    chosen=decide(client,order,case,'swap','DIFFERENT-BRAND')
    assert chosen.status_code==200,chosen.text
    assert chosen.json()['decision']['additional_payment_due']=='500.00'
    _login(client,'finance@buybetter.ng')
    assert client.post(f'/orders/{order.id}/stock-resolutions/approve',json={'note':'Approved the additional amount'}).status_code==200
    waiting=client.post(f'/orders/{order.id}/stock-resolutions/execute')
    assert waiting.status_code==200 and waiting.json()['status']=='awaiting_payment'
    db.refresh(order);assert order.current_status=='needs_resolution'
    from datetime import UTC,datetime
    proof=client.post(f'/orders/{order.id}/stock-resolutions/additional-payment-received',data={
        'bank_name':'Test Bank','transaction_reference':str(uuid4()),'amount':'500.00','currency':'NGN',
        'paid_at':datetime.now(UTC).isoformat(),'confirmed':'true','decision_hash':chosen.json()['decision']['decision_hash']},
        files={'receipt_file':('extra-payment.pdf',b'%PDF-1.7 extra receipt','application/pdf')})
    assert proof.status_code==200,proof.text
    assert proof.json()['status']=='awaiting_payment'
    done=client.post(f'/orders/{order.id}/stock-resolutions/execute')
    assert done.status_code==200,done.text
    db.refresh(order);assert order.current_status=='ready_to_pack'
    assert len(calls)==2 and calls[0]['execution_id']==calls[1]['execution_id']
    assert 'NEW-SKU' in list(db.scalars(select(OrderOperationLine.sku).where(OrderOperationLine.order_operation_id==order.id)))


def test_whole_order_cancel_requires_confirmed_refund(stock_order,monkeypatch):
    db,order,line,client=stock_order;fake_gateway(monkeypatch)
    client.post(f'/orders/{order.id}/mark-pending',json=request(line))
    _login(client,'cs@buybetter.ng')
    chosen=client.post(f'/orders/{order.id}/stock-resolutions/decision',json={'outcome':'cancel_order','customer_confirmed':True,'contact_channel':'whatsapp','note':'Customer requests whole order refund'})
    assert chosen.status_code==200,chosen.text
    _login(client,'finance@buybetter.ng')
    client.post(f'/orders/{order.id}/stock-resolutions/approve',json={'note':'Full refund approved'}).raise_for_status()
    done=client.post(f'/orders/{order.id}/stock-resolutions/execute')
    assert done.status_code==200,done.text
    db.refresh(order);assert order.current_status=='cancelled_complete'
    assert order.is_actionable is False


def test_system_shortage_uses_same_case_and_zero_stock_update_cannot_clear_it(stock_order,monkeypatch):
    db,order,line,client=stock_order
    from app.api.routes import ingest
    from app.config import RuntimeSettings
    monkeypatch.setattr(ingest,'get_settings',lambda:RuntimeSettings(ymir_ingest_secret='stock-test'))
    alert={'source_system':'woocommerce','event_id':str(uuid4()),'items':[{'sku':line.sku,'missing_quantity':1}]}
    path=f'/ingest/ymir/orders/{order.external_order_ref}/stock-shortage'
    assert client.post(path,json=alert).status_code==401
    response=client.post(path,json=alert,headers={'X-Cart-Titan-Ingest-Secret':'stock-test'})
    assert response.status_code==202,response.text
    repeated=client.post(path,json=alert,headers={'X-Cart-Titan-Ingest-Secret':'stock-test'})
    assert repeated.json()['id']==response.json()['id']
    no_shortage={**alert,'event_id':str(uuid4()),'items':[{'sku':line.sku,'missing_quantity':0}]}
    assert client.post(path,json=no_shortage,headers={'X-Cart-Titan-Ingest-Secret':'stock-test'}).status_code==422
    db.refresh(order);assert order.current_status=='needs_resolution'
    assert db.query(ResolutionCase).count()==1


def test_open_case_blocks_actions_even_if_an_external_update_changes_the_order_status(stock_order):
    db,order,line,client=stock_order
    client.post(f'/orders/{order.id}/mark-pending',json=request(line)).raise_for_status()
    order.current_status='ready_to_pack';db.commit()
    assert client.post(f'/orders/{order.id}/mark-picked',json={}).status_code==409
    result=client.post('/workflow/eligibility',json={'order_operation_ids':[str(order.id)]})
    assert result.status_code==200,result.text
    assert result.json()['items'][0]['actions']['picked']


def test_original_found_recovery_receipt_cannot_reopen_on_old_alert(stock_order,monkeypatch):
    db,order,line,client=stock_order
    payload=request(line);payload['request_id']=str(uuid4())
    first=client.post(f'/orders/{order.id}/mark-pending',json=payload)
    assert first.status_code==200
    client.post(f'/orders/{order.id}/stock-resolutions/found-original',json={'note':'Found in overflow bin'}).raise_for_status()
    replay=client.post(f'/orders/{order.id}/mark-pending',json=payload)
    assert replay.status_code==200 and replay.json()['status']=='closed'
    db.refresh(order);assert order.current_status=='ready_to_pack'


def test_false_payment_string_is_not_a_verified_payment(stock_order,monkeypatch):
    db,order,line,client=stock_order;fake_gateway(monkeypatch)
    case=client.post(f'/orders/{order.id}/mark-pending',json=request(line)).json()
    decide(client,order,case,'swap','DIFFERENT-BRAND').raise_for_status()
    _login(client,'finance@buybetter.ng')
    client.post(f'/orders/{order.id}/stock-resolutions/approve',json={'note':'Approved amount'}).raise_for_status()
    original=gateway.execute
    def malformed(payload):
        result=original(payload);result['status']='completed';result['payment']['additional_payment_verified']='false';return result
    monkeypatch.setattr(gateway,'execute',malformed)
    assert client.post(f'/orders/{order.id}/stock-resolutions/execute').status_code==409
    db.refresh(order);assert order.current_status=='needs_resolution'


def test_timeout_after_execution_recovers_receipt_without_resending_money_or_stock(stock_order,monkeypatch):
    from fastapi import HTTPException
    db,order,line,client=stock_order;calls=fake_gateway(monkeypatch)
    case=client.post(f'/orders/{order.id}/mark-pending',json=request(line)).json()
    decide(client,order,case).raise_for_status()
    _login(client,'finance@buybetter.ng')
    client.post(f'/orders/{order.id}/stock-resolutions/approve',json={'note':'Approved amount'}).raise_for_status()
    original=gateway.execute
    def uncertain(payload):original(payload);raise HTTPException(503,'Lost acknowledgement')
    monkeypatch.setattr(gateway,'execute',uncertain)
    assert client.post(f'/orders/{order.id}/stock-resolutions/execute').status_code==503
    retry=client.post(f'/orders/{order.id}/stock-resolutions/execute')
    assert retry.status_code==200,retry.text
    assert len(calls)==1
    db.refresh(order);assert order.current_status=='ready_to_pack'


def test_posted_correction_needs_finance_even_when_replacement_price_is_unchanged(stock_order,monkeypatch):
    _,order,line,client=stock_order;fake_gateway(monkeypatch,price='4000.00',posted=True)
    case=client.post(f'/orders/{order.id}/mark-pending',json=request(line)).json()
    chosen=decide(client,order,case,'swap','DIFFERENT-BRAND')
    assert chosen.status_code==200,chosen.text
    assert chosen.json()['status']=='awaiting_finance'
    assert chosen.json()['decision']['additional_payment_due']=='0.00'


def test_source_shortage_resolved_before_initial_print_returns_to_needs_printing(stock_order):
    db,order,line,client=stock_order
    db.query(PrintBatchItem).filter(PrintBatchItem.order_operation_id==order.id).delete();db.commit()
    client.post(f'/orders/{order.id}/mark-pending',json=request(line)).raise_for_status()
    client.post(f'/orders/{order.id}/stock-resolutions/found-original',json={'note':'Found original unit'}).raise_for_status()
    db.refresh(order);assert order.current_status=='needs_printing'


def test_repeated_product_lines_share_exact_system_shortage_without_exceeding_demand(stock_order,monkeypatch):
    db,order,line,client=stock_order
    from app.api.routes import ingest
    from app.config import RuntimeSettings
    db.add(OrderOperationLine(order_operation_id=order.id,external_line_ref='line-2',product_ref=line.product_ref,
        sku=line.sku,product_name_snapshot=line.product_name_snapshot,quantity_ordered=1,unit_price_amount=4000,line_total_amount=4000));db.commit()
    monkeypatch.setattr(ingest,'get_settings',lambda:RuntimeSettings(ymir_ingest_secret='stock-test'))
    alert={'source_system':'woocommerce','event_id':str(uuid4()),'items':[{'sku':line.sku,'missing_quantity':2}]}
    result=client.post(f'/ingest/ymir/orders/{order.external_order_ref}/stock-shortage',json=alert,headers={'X-Cart-Titan-Ingest-Secret':'stock-test'})
    assert result.status_code==202,result.text
    assert sum(item['missing_quantity'] for item in result.json()['items'])==2
    assert len(result.json()['items'])==2


def test_local_money_simulation_is_disabled_by_default(stock_order):
    _,order,_,client=stock_order
    _login(client,'finance@buybetter.ng')
    assert client.post(f'/orders/{order.id}/stock-resolutions/local-test-confirm').status_code==404


@pytest.mark.parametrize('allowed,base',[(False,'http://127.0.0.1:8102'),(True,'https://example.test')])
def test_test_adapter_receipts_cannot_be_accepted_as_live_execution(monkeypatch,allowed,base):
    import httpx
    from fastapi import HTTPException
    from app.config import RuntimeSettings
    monkeypatch.setattr(gateway,'get_settings',lambda:RuntimeSettings(ymir_admin_base_url=base,ymir_api_token='unit-only',resolution_test_adapter_allowed=allowed))
    monkeypatch.setattr(httpx,'request',lambda *args,**kwargs:httpx.Response(200,json={'test_adapter':True},request=httpx.Request('POST',base)))
    with pytest.raises(HTTPException) as exc:gateway.request('POST','execute',{})
    assert exc.value.status_code==503


@pytest.mark.parametrize("email", ["processor@buybetter.ng", "lead@buybetter.ng", "ops@buybetter.ng"])
def test_order_processing_and_admins_can_confirm_physical_recovery(stock_order, email):
    db, order, line, client = stock_order
    client.post(f"/orders/{order.id}/mark-pending", json=request(line)).raise_for_status()
    _login(client, email)
    response = client.post(f"/orders/{order.id}/stock-resolutions/found-original", json={"note": "Physically checked the overflow shelf"})
    assert response.status_code == 200, response.text
    db.refresh(order)
    assert order.current_status == "ready_to_pack"


@pytest.mark.parametrize("email", ["cs@buybetter.ng", "qc@buybetter.ng", "finance@buybetter.ng", "dispatch@buybetter.ng"])
def test_non_warehouse_roles_cannot_bypass_physical_recovery_ui(stock_order, email):
    db, order, line, client = stock_order
    case = client.post(f"/orders/{order.id}/mark-pending", json=request(line)).json()
    _login(client, email)
    response = client.post(f"/orders/{order.id}/stock-resolutions/found-original", json={"note": "Attempt direct API recovery"})
    assert response.status_code == 403
    db.refresh(order)
    assert order.current_status == "needs_resolution"
    assert client.get(f"/orders/{order.id}/stock-resolutions").json()["items"][0]["id"] == case["id"]
