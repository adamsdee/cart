"""A new customer decision cannot discard an old stock or money commitment."""
from fastapi import HTTPException
from sqlalchemy import select

from app.models import ResolutionCase, ResolutionItem, ResolutionExecutionEffect
from app.services import stock_resolutions as stock, stock_decisions as decisions, resolution_gateway as gateway
from app.services.resolution_finance import receipt_for_case


def _guard(db,case):
    if decisions.current_effect(db,case,'stock_resolution') or receipt_for_case(db,case):
        raise HTTPException(409,'Execution or a financial transfer has already been recorded. Keep this case for correction; its decision cannot be discarded.')


def _archive(db,order,case,*,actor,note):
    db.add(ResolutionExecutionEffect(resolution_case_id=case.id,effect_type='stock_decision_archive',
        effect_status='completed',target_system='cart_titan',request_payload_json={
            'decision':case.decision_json,'approved_by':case.approved_by_actor_ref,
            'approved_at':case.approved_at.isoformat() if case.approved_at else None,
            'abandoned_by':actor,'reason':note}))
    case.decision_json=None;case.approved_at=None;case.approved_by_actor_ref=None;case.requires_approval=False
    case.current_status='requested';case.financial_effect_mode=None;case.customer_visible_outcome=None
    for item in db.scalars(select(ResolutionItem).where(ResolutionItem.resolution_case_id==case.id)):
        item.requested_outcome='awaiting_customer';item.quantity_approved=None
        item.replacement_product_ref=None;item.replacement_sku_snapshot=None;item.price_difference_mode=None
    stock.event(db,case,order,'stock_decision_abandoned',actor,
        'Previous agreement retained in history. Customer Service must record a new customer decision. '+note)


def abandon(db,order_id,payload,*,actor):
    order=stock.order_for_update(db,order_id)
    existing=db.get(ResolutionExecutionEffect,payload.request_id)
    if existing:
        old_case=db.get(ResolutionCase,existing.resolution_case_id)
        if (old_case.order_operation_id!=order_id or existing.effect_type!='stock_reservation_release'
            or existing.request_payload_json.get('decision',{}).get('decision_hash')!=payload.decision_hash
            or existing.request_payload_json.get('reason')!=payload.note.strip()):
            raise HTTPException(409,'This request identity already belongs to another release')
        return old_case if existing.effect_status=='completed' else resume(db,order_id,actor=actor)
    case=stock.active_case(db,order_id)
    if not case or not case.decision_json or case.decision_json['decision_hash']!=payload.decision_hash:
        raise HTTPException(409,'Review the current customer decision before changing it')
    _guard(db,case)
    if case.current_status in {'releasing_stock','stock_release_review'}:
        raise HTTPException(409,'Check the original stock release before starting another')
    reservation=decisions.current_effect(db,case,'stock_reservation')
    release=ResolutionExecutionEffect(id=payload.request_id,resolution_case_id=case.id,effect_type='stock_reservation_release',
        effect_status='pending',target_system='ymir' if reservation else 'cart_titan',request_payload_json={
            'reservation_id':str(reservation.id) if reservation else None,'case_id':str(case.id),
            'decision':case.decision_json,'reason':payload.note.strip()})
    db.add(release)
    if reservation:
        case.current_status='releasing_stock';db.commit()
        return resume(db,order_id,actor=actor)
    release.effect_status='completed'
    _archive(db,order,case,actor=actor,note=payload.note.strip());db.commit();return case


def resume(db,order_id,*,actor):
    order=stock.order_for_update(db,order_id);case=stock.active_case(db,order_id)
    if not case or not case.decision_json or case.current_status not in {'releasing_stock','stock_release_review'}:
        raise HTTPException(409,'No replacement release is awaiting confirmation')
    _guard(db,case)
    effect=decisions.current_effect(db,case,'stock_reservation_release')
    if not effect:raise HTTPException(409,'The original release intent is missing; keep this case paused')
    case_id=case.id;effect_id=effect.id;payload=effect.request_payload_json
    db.commit()
    try:
        result=gateway.release(payload)
        if (result.get('reservation_id')!=payload['reservation_id']
            or result.get('decision_hash')!=payload['decision']['decision_hash']
            or result.get('native_released_confirmed') is not True or result.get('storefront_released_confirmed') is not True
            or result.get('status') not in {'released','release_pending'}):
            raise HTTPException(409,'The original replacement commitment release is not confirmed')
    except HTTPException:
        db.expire_all();order=stock.order_for_update(db,order_id);case=db.get(ResolutionCase,case_id);effect=db.get(ResolutionExecutionEffect,effect_id)
        if effect.effect_status=='completed':return case
        effect.effect_status='unknown';case.current_status='stock_release_review';db.commit();raise
    db.expire_all();order=stock.order_for_update(db,order_id);case=db.get(ResolutionCase,case_id);effect=db.get(ResolutionExecutionEffect,effect_id)
    if effect.effect_status=='completed':return case
    effect.response_payload_json=result
    if result['status']=='release_pending' or result.get('publication_confirmed') is not True:
        effect.effect_status='pending';case.current_status='stock_release_review';db.commit();return case
    effect.effect_status='completed'
    _archive(db,order,case,actor=actor,note=payload['reason']);db.commit();return case
