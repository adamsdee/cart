"""Customer intent, finance approval and verified effects for stock cases."""
import hashlib
import json
import re
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from app.models import OrderOperationLine, ResolutionItem, ResolutionExecutionEffect, ResolutionCase, PrintBatchItem
from app.schemas.stock_resolutions import CustomerDecisionRequest
from app.services import stock_resolutions as stock, resolution_gateway as gateway


def money(value):
    try:
        amount=Decimal(str(value))
        if not amount.is_finite(): raise ValueError()
        return amount.quantize(Decimal('.01'))
    except (InvalidOperation,ValueError): raise HTTPException(409,'Invalid monetary amount')


def line_snapshot(line):
    fields='external_line_ref product_ref barcode sku product_name_snapshot variant_name_snapshot quantity_ordered unit_price_amount line_total_amount requires_qc_attention'.split()
    return {field:str(getattr(line,field)) if field in {'unit_price_amount','line_total_amount'} else getattr(line,field) for field in fields}


def current_effect(db,case,kind):
    return db.scalar(select(ResolutionExecutionEffect).where(ResolutionExecutionEffect.resolution_case_id==case.id,
        ResolutionExecutionEffect.effect_type==kind,
        ResolutionExecutionEffect.request_payload_json['decision']['decision_hash'].as_string()==case.decision_json['decision_hash']))


def reviewed_money(db,order,case,*,native=None):
    native=native or gateway.preview(order)
    lines=list(db.scalars(select(OrderOperationLine).where(OrderOperationLine.order_operation_id==order.id)))
    items=list(db.scalars(select(ResolutionItem).where(ResolutionItem.resolution_case_id==case.id)))
    if native.get('test_adapter') is not False:
        result={'original_total':str(money(order.order_total_amount)),
            'items':[{'id':str(item.id),'original_paid_amount':str(money(Decimal(str(line.line_total_amount))*item.quantity_requested/line.quantity_ordered))}
                for item in items for line in lines if line.id==item.order_operation_line_id]}
        result['version']=hashlib.sha256(json.dumps(result,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        return result
    review=native.get('money_review') or {}
    if not review.get('version') or review.get('currency')!=order.currency_code or money(review['original_total'])!=money(order.order_total_amount):
        raise HTTPException(409,'The original payment and taxes need a native review before recording a customer decision')
    result=[];used=set()
    for item in items:
        line=next((row for row in lines if row.id==item.order_operation_line_id),None)
        if line is None:raise HTTPException(409,'The affected original line no longer exists')
        ref=str(line.external_line_ref or '')
        match=re.fullmatch(r'(?:woo:(?:line|order_line):|gid://shopify/LineItem/)?([1-9][0-9]*)',ref)
        candidates=[row for row in review['lines'] if row['line_ref']==match.group(1)] if match else [row for row in review['lines'] if row['sku']==line.sku]
        if (len(candidates)!=1 or candidates[0]['line_ref'] in used or candidates[0]['sku']!=line.sku
            or candidates[0]['quantity']!=line.quantity_ordered or item.quantity_requested>line.quantity_ordered):
            raise HTTPException(409,'The original paid product identities or quantities need checking')
        current=candidates[0];used.add(current['line_ref'])
        result.append({'id':str(item.id),'original_paid_amount':str(money(Decimal(current['paid_total'])*item.quantity_requested/current['quantity']))})
    return {'version':review['version'],'original_total':review['original_total'],'items':result}


def record_decision(db,order_id: UUID,request: CustomerDecisionRequest,*,actor: str):
    order=stock.order_for_update(db,order_id);case=stock.active_case(db,order_id)
    if case is None: raise HTTPException(409,'No open stock case')
    if case.decision_json: raise HTTPException(409,'A customer decision is already recorded; resolve it before changing this order')
    if len(request.note.strip())<3: raise HTTPException(422,'Record what the customer agreed')
    lines=list(db.scalars(select(OrderOperationLine).where(OrderOperationLine.order_operation_id==order_id)))
    by_id={line.id:line for line in lines}
    items=list(db.scalars(select(ResolutionItem).where(ResolutionItem.resolution_case_id==case.id)))
    original=[line_snapshot(line) for line in lines]
    proposed={str(line.id):line_snapshot(line) for line in lines}
    choices={choice.resolution_item_id:choice for choice in request.items}
    if request.outcome=='resolve_items' and (set(choices)!={item.id for item in items} or len(choices)!=len(request.items)):
        raise HTTPException(422,'Choose an outcome for every missing product exactly once')
    if request.outcome=='cancel_order' and request.items:
        raise HTTPException(422,'Whole-order cancellation does not take individual replacement choices')
    native=gateway.preview(order)
    if not isinstance(native.get('posted_correction_required'),bool) or not native.get('source_fingerprint'):
        raise HTTPException(503,'Native order status could not be verified')
    review=reviewed_money(db,order,case,native=native)
    if native.get('test_adapter') is False and request.money_review_version!=review['version']:
        raise HTTPException(409,'The paid amounts or tax changed. Review the current refund and confirm the customer decision again.')
    paid={row['id']:money(row['original_paid_amount']) for row in review['items']}
    delta=Decimal('0');outcomes=[];has_refund=request.outcome=='cancel_order'
    for item in items:
        line=by_id.get(item.order_operation_line_id)
        if line is None or item.quantity_requested>line.quantity_ordered:
            raise HTTPException(409,'The original order changed; review the missing products again')
        if request.outcome=='cancel_order':
            item.requested_outcome='cancel_order';continue
        choice=choices[item.id];qty=item.quantity_requested
        removed=paid[str(item.id)]
        removed_net=money(Decimal(str(line.line_total_amount))*qty/line.quantity_ordered)
        target=proposed[str(line.id)]
        target['quantity_ordered']-=qty
        target['line_total_amount']=str(money(line.line_total_amount)-removed_net)
        replacement=None
        if choice.outcome=='swap':
            if not choice.replacement_product_ref: raise HTTPException(422,'Select a replacement product')
            replacement=gateway.product(choice.replacement_product_ref,order=order,quantity=qty)
            if not replacement.get('sku') or not replacement.get('name') or replacement.get('currency')!=order.currency_code:
                raise HTTPException(409,'Replacement product identity or currency does not match')
            if replacement['sku']==line.sku:
                raise HTTPException(409,'The missing product cannot replace itself. Order Processing must confirm that the original products were found.')
            if Decimal(str(replacement.get('available_quantity',0)))<qty:
                raise HTTPException(409,'The replacement does not have enough available stock')
            price=money(replacement['unit_price'])
            if replacement.get('price_version') and (choice.replacement_price_version!=replacement['price_version'] or
                choice.replacement_unit_price is None or money(choice.replacement_unit_price)!=price):
                raise HTTPException(409,'The replacement price changed or was not reviewed. Search again and confirm the updated amount.')
            if price<0: raise HTTPException(409,'The replacement price is invalid')
            new_total=money(price*qty)
            delta+=new_total-removed
            proposed['replacement:'+str(item.id)]={'external_line_ref':'resolution:'+str(item.id),
                'product_ref':str(replacement['product_ref']),'barcode':replacement.get('barcode'),'sku':replacement['sku'],
                'product_name_snapshot':replacement['name'],'variant_name_snapshot':None,'quantity_ordered':qty,
                'unit_price_amount':str(price),'line_total_amount':str(new_total),'requires_qc_attention':True}
            item.replacement_product_ref=str(replacement['product_ref']);item.replacement_sku_snapshot=replacement['sku']
            item.price_difference_mode='additional_payment' if new_total>removed else 'refund' if new_total<removed else 'no_difference'
        else:
            if choice.replacement_product_ref: raise HTTPException(422,'A refund cannot also select a replacement')
            has_refund=True;delta-=removed
        item.requested_outcome=choice.outcome
        outcomes.append({'resolution_item_id':str(item.id),'original_sku':item.sku_snapshot,'quantity':qty,
            'original_line_ref':line.external_line_ref,'original_product_ref':line.product_ref,
            'outcome':choice.outcome,'original_amount':str(removed),'replacement':replacement})
    final=[] if request.outcome=='cancel_order' else [line for line in proposed.values() if line['quantity_ordered']>0]
    if request.outcome=='resolve_items' and not final:
        raise HTTPException(422,'No products would remain; choose full-order cancellation and agree its refund instead')
    refund=money(order.order_total_amount) if request.outcome=='cancel_order' else money(max(Decimal('0'),-delta))
    extra=money(max(Decimal('0'),delta))
    needs_finance=has_refund or delta!=0 or native['posted_correction_required']
    decision={'outcome':request.outcome,'customer_confirmed':True,'contact_channel':request.contact_channel,'note':request.note.strip(),
        'recorded_by':actor,'recorded_at':datetime.now(UTC).isoformat(),'original_lines':original,'final_lines':final,
        'original_total':str(money(order.order_total_amount)),'final_total':str(money(order.order_total_amount)+delta),
        'currency':order.currency_code,'refund_due':str(refund),'additional_payment_due':str(extra),
        'items':outcomes,'native_preview':native,'requires_finance':needs_finance,'source':gateway.source(order)}
    printed=db.scalar(select(PrintBatchItem.print_batch_id).where(PrintBatchItem.order_operation_id==order_id).limit(1))
    decision['return_status']='ready_to_pack' if printed else 'needs_printing'
    if request.outcome=='cancel_order':decision['final_total']='0.00'
    if money(decision['final_total'])<0:raise HTTPException(409,'The proposed contents do not reconcile with the original order total')
    decision['decision_hash']=hashlib.sha256(json.dumps(decision,sort_keys=True,separators=(',',':'),default=str).encode()).hexdigest()
    case.decision_json=decision
    reserve_required = native.get('reservation_required') is True and any(item['outcome']=='swap' for item in outcomes)
    case.current_status='reserving_stock' if reserve_required else 'awaiting_finance' if needs_finance else 'approved'
    case.requires_approval=needs_finance
    case.financial_effect_mode='full_refund' if request.outcome=='cancel_order' else 'partial_refund' if refund else 'additional_payment' if extra else 'no_difference'
    stock.event(db,case,order,'customer_decision_recorded',actor,f'{request.outcome}: {request.note.strip()}')
    if reserve_required:
        effect=ResolutionExecutionEffect(resolution_case_id=case.id,effect_type='stock_reservation',effect_status='pending',target_system='ymir')
        db.add(effect);db.flush()
        effect.request_payload_json={'reservation_id':str(effect.id),'case_id':str(case.id),'decision':decision}
    db.commit()
    return reserve_stock(db,order_id,actor=actor) if reserve_required else case


def reserve_stock(db,order_id,*,actor):
    order=stock.order_for_update(db,order_id);case=stock.active_case(db,order_id)
    if not case or case.current_status not in {'reserving_stock','stock_reservation_review'}:
        raise HTTPException(409,'There is no pending replacement reservation to check')
    effect=current_effect(db,case,'stock_reservation')
    if not effect or not effect.request_payload_json:
        raise HTTPException(409,'The saved replacement reservation intent is missing; keep the case paused')
    identifier=case.id;effect_id=effect.id;payload=effect.request_payload_json
    db.commit()  # The same durable intent is sent again after a lost acknowledgement.
    try:
        result=gateway.reserve(payload)
        decision=payload['decision']
        expected=defaultdict(Decimal);actual=defaultdict(Decimal)
        for item in decision['items']:
            if item['outcome']=='swap':expected[item['replacement']['odoo_product_id']]+=Decimal(str(item['quantity']))
        for line in result.get('lines',[]):actual[line['product_id']]+=Decimal(str(line['reserved_quantity']))
        if (result.get('reservation_id')!=str(effect_id) or result.get('decision_hash')!=decision['decision_hash']
            or result.get('status')!='reserved' or result.get('native_confirmed') is not True
            or result.get('availability_confirmed') is not True
            or not result.get('native_picking_id') or result.get('expires_at') is not None or actual!=expected):
            raise HTTPException(409,'The complete replacement reservation has not been confirmed; the order stays paused')
    except (HTTPException,KeyError,TypeError,InvalidOperation) as exc:
        db.expire_all();order=stock.order_for_update(db,order_id);case=db.get(ResolutionCase,identifier)
        effect=db.get(ResolutionExecutionEffect,effect_id)
        if (not case.decision_json or case.decision_json['decision_hash']!=payload['decision']['decision_hash']
            or case.current_status in {'releasing_stock','stock_release_review'}):return case
        # A slower timed-out caller must not overwrite another caller's success.
        if effect.effect_status=='reserved':return case
        effect.effect_status='unknown';case.current_status='stock_reservation_review';db.commit()
        if isinstance(exc,HTTPException):raise
        raise HTTPException(503,'Replacement stock could not be verified; check the saved reservation again') from exc
    db.expire_all();order=stock.order_for_update(db,order_id);case=db.get(ResolutionCase,identifier)
    effect=db.get(ResolutionExecutionEffect,effect_id)
    if (not case.decision_json or case.decision_json['decision_hash']!=payload['decision']['decision_hash']
        or case.current_status in {'releasing_stock','stock_release_review'}):return case
    if effect.effect_status=='reserved':return case
    effect.effect_status='reserved';effect.response_payload_json=result
    case.current_status='awaiting_finance' if case.decision_json['requires_finance'] else 'approved'
    stock.event(db,case,order,'replacement_stock_reserved',actor,'Odoo confirmed the replacement quantities; fulfilment remains paused')
    db.commit();return case


def approve(db,order_id,*,actor,note):
    order=stock.order_for_update(db,order_id);case=stock.active_case(db,order_id)
    if not case or not case.decision_json: raise HTTPException(409,'Record the customer decision first')
    if case.current_status=='approved':return case
    if case.current_status!='awaiting_finance':raise HTTPException(409,'The case is not awaiting finance approval')
    if len(note.strip())<3:raise HTTPException(422,'Record the finance approval note')
    case.current_status='approved';case.approved_by_actor_ref=actor;case.approved_at=datetime.now(UTC)
    stock.event(db,case,order,'stock_decision_finance_approved',actor,note.strip());db.commit();return case


def apply_receipt(db,order,case,effect,result,actor):
    decision=case.decision_json
    if result.get('execution_id')!=str(effect.id) or result.get('decision_hash')!=decision['decision_hash']:
        raise HTTPException(409,'Execution acknowledgement does not match the approved decision')
    state=result.get('status')
    if state not in {'completed','awaiting_payment','awaiting_refund','needs_review','pending'}:
        raise HTTPException(409,'Execution acknowledgement has an unsupported state')
    effect.response_payload_json=result;effect.effect_status=state
    if state!='completed':
        case.current_status=state
        stock.event(db,case,order,'stock_resolution_'+state,actor,result.get('message') or state)
        db.commit();return case
    payment=result.get('payment') or {};native=result.get('native') or {}
    if native.get('confirmed') is not True or result.get('source_lines_confirmed') is not True:
        raise HTTPException(409,'Native order changes have not been confirmed')
    from app.services import warehouse_cancellation
    if warehouse_cancellation.required(case):
        physical = warehouse_cancellation.confirmation(db, case)
        if (not physical or native.get('warehouse_confirmation_id') != physical['id']
                or native.get('warehouse_confirmation_verified') is not True):
            raise HTTPException(409,'The native correction must identify the goods confirmed by Warehouse')
    bindings={}
    if decision['native_preview'].get('test_adapter') is False and result.get('test_adapter') is True:
        raise HTTPException(409,'A local simulator cannot confirm native order changes')
    if decision['native_preview'].get('reservation_required') is True and any(item['outcome']=='swap' for item in decision['items']):
        reservation=current_effect(db,case,'stock_reservation')
        if (not reservation or native.get('reservation_id')!=str(reservation.id)
            or native.get('reservation_consumed_once') is not True or result.get('storefront_confirmed') is not True):
            raise HTTPException(409,'The exact replacement commitment and storefront result are not confirmed')
        expected={line['external_line_ref']:line for line in decision['final_lines'] if str(line.get('external_line_ref','')).startswith('resolution:')}
        received=result.get('line_bindings') or []
        bindings={line['cart_line_ref']:line for line in received}
        if len(bindings)!=len(received) or set(bindings)!=set(expected) or any(
            not bindings[key].get('external_line_ref') or bindings[key].get('product_ref')!=value['product_ref'] for key,value in expected.items()):
            raise HTTPException(409,'The replacement native line identities are incomplete or conflicting')
    if money(result.get('final_total'))!=money(decision['final_total']) or result.get('currency')!=decision['currency']:
        raise HTTPException(409,'Native amounts do not match the customer decision')
    if money(decision['additional_payment_due'])>0:
        from app.services.resolution_finance import payment_matches
        if not payment_matches(db,case,payment,purpose='additional_payment'):
            raise HTTPException(409,'Finance must attach the customer receipt and separately confirm the additional payment was received')
    if money(decision['refund_due'])>0:
        from app.services.resolution_finance import payment_matches,receipt_for_case
        if receipt_for_case(db,case) and payment.get('refund_confirmation_source')!='finance_manual':
            raise HTTPException(409,'The native result must identify the refund transfer already confirmed by Finance')
        confirmed=payment_matches(db,case,payment) if payment.get('refund_confirmation_source')=='finance_manual' else payment.get('refund_verified') is True
        if not confirmed or not payment.get('refund_reference') or money(payment.get('refund_amount'))!=money(decision['refund_due']):
            raise HTTPException(409,'The agreed refund has not been confirmed')
    if decision['native_preview']['posted_correction_required'] and (not case.approved_by_actor_ref or not native.get('corrective_record_refs')):
        raise HTTPException(409,'Posted records need finance-approved corrective evidence')
    # Preserve original commercial history in the immutable approved decision.
    if decision['outcome']!='cancel_order':
        for line in db.scalars(select(OrderOperationLine).where(OrderOperationLine.order_operation_id==order.id)):
            db.delete(line)
        db.flush()
        for fields in decision['final_lines']:
            values=dict(fields)
            if values['external_line_ref'] in bindings:
                values['external_line_ref']=str(bindings[values['external_line_ref']]['external_line_ref'])
            values['unit_price_amount']=money(values['unit_price_amount']);values['line_total_amount']=money(values['line_total_amount'])
            db.add(OrderOperationLine(order_operation_id=order.id,**values))
        order.order_total_amount=money(decision['final_total'])
    case.current_status='closed';case.customer_visible_outcome='Order cancelled and refunded' if decision['outcome']=='cancel_order' else 'Customer decision applied; remaining products require picking'
    target='cancelled_complete' if decision['outcome']=='cancel_order' else decision.get('return_status','ready_to_pack')
    stock.event(db,case,order,'stock_resolution_applied',actor,case.customer_visible_outcome,to_status=target)
    if decision['outcome']=='cancel_order':order.is_actionable=False
    db.commit();return case


def execute(db,order_id,*,actor):
    order=stock.order_for_update(db,order_id);case=stock.active_case(db,order_id)
    if not case:
        closed=db.scalar(select(ResolutionCase).where(ResolutionCase.order_operation_id==order_id,
            ResolutionCase.resolution_type=='stock_exception',ResolutionCase.current_status=='closed',ResolutionCase.decision_json["decision_hash"].as_string().is_not(None))
            .order_by(ResolutionCase.created_at.desc()).limit(1))
        if closed:return closed
        raise HTTPException(409,'No approved customer decision')
    if not case.decision_json or case.current_status not in {'approved','pending','awaiting_payment','awaiting_refund','needs_review'}:
        raise HTTPException(409,'Finance approval is required before execution')
    from app.services import warehouse_cancellation
    physical = warehouse_cancellation.confirmation(db, case) if warehouse_cancellation.required(case) else None
    if warehouse_cancellation.required(case) and not physical:
        raise HTTPException(409,'Warehouse must confirm physically present goods before cancellation can restore stock')
    existing=current_effect(db,case,'stock_resolution')
    fresh=existing is None
    if fresh:
        existing=ResolutionExecutionEffect(resolution_case_id=case.id,effect_type='stock_resolution',effect_status='pending',target_system='ymir')
        db.add(existing);db.flush()
        existing.request_payload_json={'execution_id':str(existing.id),'case_id':str(case.id),'decision':case.decision_json,
            'finance_approval':{'actor':case.approved_by_actor_ref,'at':case.approved_at.isoformat() if case.approved_at else None}}
        case.current_status='pending';db.commit()
    # A timeout may follow a successful execution. Check the same receipt before
    # repeating any write; the durable UUID is also the Ymir idempotency key.
    try:
        from app.services import resolution_finance
        if case.decision_json['outcome']=='cancel_order' and 'reported_missing_items' not in existing.request_payload_json:
            original_lines={line.id:line for line in db.scalars(select(OrderOperationLine).where(
                OrderOperationLine.order_operation_id==order.id))}
            missing={}
            for item in db.scalars(select(ResolutionItem).where(ResolutionItem.resolution_case_id==case.id)):
                line=original_lines.get(item.order_operation_line_id)
                if line is None or not line.external_line_ref:
                    raise HTTPException(409,'The original missing goods need exact order line identities before cancellation')
                missing[line.external_line_ref]=missing.get(line.external_line_ref,0)+item.quantity_requested
            existing.request_payload_json={**existing.request_payload_json,'reported_missing_items':[
                {'line_ref':reference,'quantity':quantity} for reference,quantity in sorted(missing.items())]}
            db.commit()
        if physical and not existing.request_payload_json.get('warehouse_confirmation'):
            existing.request_payload_json={**existing.request_payload_json,'warehouse_confirmation':physical}
            db.commit()
        evidence=resolution_finance.summary(resolution_finance.receipt_for_case(db,case))
        saved=existing.request_payload_json.get('financial_confirmation')
        if evidence and (not saved or not saved.get('odoo_journal') and evidence.get('odoo_journal')):
            if saved and {key:value for key,value in saved.items() if key!='odoo_journal'}!={key:value for key,value in evidence.items() if key!='odoo_journal'}:
                raise HTTPException(409,'The confirmed transfer evidence changed; keep its original execution paused')
            existing.request_payload_json={**existing.request_payload_json,'financial_confirmation':evidence}
            db.commit()  # Bind the separately confirmed evidence before sending it.
        execution_payload=existing.request_payload_json
        result=gateway.execute(execution_payload) if fresh else gateway.receipt(str(existing.id))
        if (not fresh and result.get('execution_id')==str(existing.id) and result.get('retry_safe') is True
            and (result.get('status') in {'pending','not_received','needs_review'} or
                 result.get('status') in {'awaiting_refund','awaiting_payment'} and evidence)):
            result=gateway.execute(execution_payload)
    except HTTPException:
        db.expire_all();order=stock.order_for_update(db,order_id);case=db.get(ResolutionCase,case.id)
        existing=db.get(ResolutionExecutionEffect,existing.id)
        if case.current_status=='closed' or existing.effect_status=='completed':return case
        existing.effect_status='unknown';case.current_status='needs_review';db.commit();raise
    # Re-lock after HTTP and reject stale acknowledgement after another actor.
    db.expire_all();order=stock.order_for_update(db,order_id);case=db.get(ResolutionCase,case.id)
    existing=db.get(ResolutionExecutionEffect,existing.id)
    if case.current_status=='closed':return case
    return apply_receipt(db,order,case,existing,result,actor)
