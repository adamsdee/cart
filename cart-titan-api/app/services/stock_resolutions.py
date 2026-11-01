"""One product-shortage case for manual and system intake.

Stock alerts are observations. Only an explicit, authorised decision can release
the hold; later product quantity changes cannot erase that decision.
"""
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import OrderOperation, OrderOperationLine, ResolutionCase, ResolutionItem, ResolutionEvent, ResolutionExecutionEffect, FulfillmentEvent, PrintBatchItem
from app.schemas.stock_resolutions import MarkPendingRequest
from app.config import get_settings

OPEN = ("closed", "rejected")
PRE_PICK = {"needs_printing", "ready_to_pack", "picked", "ready", "needs_resolution", "needs_reconciliation"}


def order_version(order: OrderOperation) -> str:
    """Bind an observation to this attempt and its latest operational change."""
    return f"{order.active_attempt_key or ''}:{order.latest_operational_event_at.isoformat()}"


def order_for_update(db: Session, order_id: UUID) -> OrderOperation:
    order = db.scalar(select(OrderOperation).where(OrderOperation.id == order_id)
        .with_for_update().execution_options(populate_existing=True))
    if order is None:
        raise HTTPException(404, "Order not found")
    return order


def active_case(db: Session, order_id: UUID) -> ResolutionCase | None:
    return db.scalar(select(ResolutionCase).where(ResolutionCase.order_operation_id == order_id,
        ResolutionCase.resolution_type == "stock_exception", ResolutionCase.current_status.notin_(OPEN))
        .order_by(ResolutionCase.created_at).limit(1))


def event(db: Session, case: ResolutionCase, order: OrderOperation, kind: str, actor: str, note: str, source="internal",to_status=None):
    identifier=uuid4();now=datetime.now(UTC);previous=order.current_status
    if to_status:order.current_status=to_status
    db.add(ResolutionEvent(id=identifier,resolution_case_id=case.id,event_type=kind,event_note=note,actor_ref=actor,event_source=source,created_at=now,updated_at=now))
    db.add(FulfillmentEvent(id=identifier,order_operation_id=order.id,event_type=kind,from_status=previous,
        to_status=order.current_status,actor_type="system" if source=="ymir" else "user",actor_ref=actor,note=note,occurred_at=now))
    order.latest_operational_event_at = now


def mark_pending(db: Session, order_id: UUID, request: MarkPendingRequest, *, actor: str, source="warehouse") -> ResolutionCase:
    order = order_for_update(db, order_id)
    receipt=db.get(ResolutionEvent,request.request_id)
    if receipt is not None:
        recorded_case=db.get(ResolutionCase,receipt.resolution_case_id)
        if recorded_case.order_operation_id != order_id:
            raise HTTPException(409,"Request identity belongs to a different order")
        return recorded_case
    if source == "ymir":
        if order.current_status not in PRE_PICK:
            raise HTTPException(409, "The order is no longer eligible for a pre-handover stock case")
        applied = db.scalar(select(ResolutionCase.id).where(
            ResolutionCase.order_operation_id == order_id,
            ResolutionCase.current_status == "closed",
            ResolutionCase.decision_json["decision_hash"].as_string().is_not(None)).limit(1))
        if applied:
            raise HTTPException(409, "The original order attempt has already been corrected")
    case = active_case(db, order_id)
    if case is None:
        other=db.scalar(select(ResolutionCase.id).where(ResolutionCase.order_operation_id==order_id,
            ResolutionCase.current_status.notin_(OPEN)).limit(1))
        if other:raise HTTPException(409,"This order already has an unresolved case; review it before opening another")
        allowed = order.current_status in PRE_PICK if source=="ymir" else order.current_status=="ready_to_pack"
        if not allowed:
            raise HTTPException(409, "Mark as pending is available from Ready to Pack")
    lines = {line.id:line for line in db.scalars(select(OrderOperationLine)
        .where(OrderOperationLine.order_operation_id==order_id).execution_options(populate_existing=True))}
    if len({item.order_line_id for item in request.items}) != len(request.items):
        raise HTTPException(422, "Choose each missing product once")
    for item in request.items:
        line = lines.get(item.order_line_id)
        if line is None or item.missing_quantity > line.quantity_ordered:
            raise HTTPException(422, "Missing quantity must belong to this order and cannot exceed the ordered quantity")
    if case is None:
        case = ResolutionCase(order_operation_id=order_id,resolution_type="stock_exception",resolution_stage="pre_handover",
            current_status="requested",request_source=source,request_channel="system" if source=="ymir" else "operator",
            request_reason_code=request.reason,request_reason_note=request.note,requested_by_actor_ref=actor,
            requires_approval=False)
        db.add(case);db.flush()
    # Once the customer has chosen, incoming observations cannot replace it.
    if case.decision_json:
        db.add(ResolutionEvent(id=request.request_id,resolution_case_id=case.id,event_type="shortage_intake_received",
            event_note="Existing customer decision retained",actor_ref=actor,event_source=source))
        db.commit()
        return case
    existing = {item.order_operation_line_id:item for item in db.scalars(select(ResolutionItem).where(ResolutionItem.resolution_case_id==case.id))}
    changed=[]
    for missing in request.items:
        line = lines[missing.order_line_id]
        item = existing.get(line.id)
        if item is None:
            item = ResolutionItem(resolution_case_id=case.id,order_operation_line_id=line.id,product_ref=line.product_ref,
                sku_snapshot=line.sku,quantity_requested=missing.missing_quantity,requested_outcome="awaiting_customer")
            db.add(item);changed.append(f"{line.sku}: {missing.missing_quantity} missing")
        elif missing.missing_quantity > item.quantity_requested:
            item.quantity_requested=missing.missing_quantity;changed.append(f"{line.sku}: {missing.missing_quantity} missing")
    if changed:
        event(db,case,order,"stock_shortage_reported",actor,"; ".join(changed)+(f". {request.note}" if request.note else ""),source,to_status="needs_resolution")
        db.flush()
    db.add(ResolutionEvent(id=request.request_id,resolution_case_id=case.id,event_type="shortage_intake_received",
        event_note="System shortage received" if source=="ymir" else "Warehouse shortage received",actor_ref=actor,event_source=source))
    db.commit()
    return case


def found_original(db: Session, order_id: UUID, *, actor: str, note: str) -> ResolutionCase:
    if len(note.strip()) < 3:
        raise HTTPException(422,"Explain where the original products were found")
    order=order_for_update(db,order_id)
    case=active_case(db,order_id)
    if case is None:
        # A repeated recovery must not undo a later business state.
        closed=db.scalar(select(ResolutionCase).where(ResolutionCase.order_operation_id==order_id,
            ResolutionCase.resolution_type=="stock_exception",ResolutionCase.current_status=="closed")
            .order_by(ResolutionCase.created_at.desc()).limit(1))
        if closed and closed.customer_visible_outcome=="Original products found": return closed
        raise HTTPException(409,"No open stock case")
    if case.decision_json:
        raise HTTPException(409,"The customer has already agreed a decision; resolve that decision before changing this order")
    other_case=db.scalar(select(ResolutionCase.id).where(ResolutionCase.order_operation_id==order_id,
        ResolutionCase.id!=case.id,ResolutionCase.current_status.notin_(OPEN)).limit(1))
    if other_case or order.current_status!="needs_resolution":
        raise HTTPException(409,"Resolve the other order hold before returning to picking")
    for item in db.scalars(select(ResolutionItem).where(ResolutionItem.resolution_case_id==case.id)):
        item.requested_outcome="original_found";item.quantity_approved=item.quantity_requested
    case.current_status="closed";case.customer_visible_outcome="Original products found"
    printed=db.scalar(select(PrintBatchItem.print_batch_id).where(PrintBatchItem.order_operation_id==order_id).limit(1))
    event(db,case,order,"original_products_found",actor,note.strip(),to_status="ready_to_pack" if printed else "needs_printing")
    db.commit()
    return case


def case_view(db: Session, case: ResolutionCase) -> dict:
    from app.services import resolution_finance
    items=list(db.scalars(select(ResolutionItem).where(ResolutionItem.resolution_case_id==case.id)))
    events=list(db.scalars(select(ResolutionEvent).where(ResolutionEvent.resolution_case_id==case.id).order_by(ResolutionEvent.created_at)))
    lines={line.id:line for line in db.scalars(select(OrderOperationLine).where(OrderOperationLine.order_operation_id==case.order_operation_id))}
    effects=list(db.scalars(select(ResolutionExecutionEffect).where(ResolutionExecutionEffect.resolution_case_id==case.id)))
    financial=resolution_finance.summary(resolution_finance.receipt_for_case(db,case))
    return {"id":str(case.id),"status":case.current_status,"source":case.request_source,"reason":case.request_reason_code,
        "refund_confirmation":financial if financial and financial["purpose"]=="refund" else None,
        "additional_payment_confirmation":financial if financial and financial["purpose"]=="additional_payment" else None,
        "financial_confirmation_recorded":bool(financial and case.decision_json and financial["decision_hash"]==case.decision_json.get("decision_hash")),
        "previous_decisions":[effect.request_payload_json for effect in effects if effect.effect_type=='stock_decision_archive'],
        "local_test_adapter":get_settings().resolution_test_adapter_allowed and (not case.decision_json or
            case.decision_json.get('native_preview',{}).get('test_adapter') is True),
        "money_review_required":True,
        "note":case.request_reason_note,"decision":case.decision_json,"outcome":case.customer_visible_outcome,
        "items":[{"id":str(item.id),"order_line_id":str(item.order_operation_line_id),"sku":item.sku_snapshot,
            "name":lines[item.order_operation_line_id].product_name_snapshot if item.order_operation_line_id in lines else item.sku_snapshot,
            "missing_quantity":item.quantity_requested,"original_paid_amount":str((Decimal(str(lines[item.order_operation_line_id].line_total_amount))*item.quantity_requested/lines[item.order_operation_line_id].quantity_ordered).quantize(Decimal(".01"))) if item.order_operation_line_id in lines else None,"requested_outcome":item.requested_outcome,
            "replacement_sku":item.replacement_sku_snapshot} for item in items],
        "effects":[{"id":str(effect.id),"type":effect.effect_type,"status":effect.effect_status,"result":effect.response_payload_json} for effect in effects],
        "events":[{"type":e.event_type,"note":e.event_note,"actor":e.actor_ref,"at":e.created_at.isoformat()} for e in events if e.event_type!="shortage_intake_received"]}


def list_cases(db: Session, order_id: UUID) -> list[dict]:
    return [case_view(db,case) for case in db.scalars(select(ResolutionCase).where(ResolutionCase.order_operation_id==order_id,
        ResolutionCase.resolution_type=="stock_exception").order_by(ResolutionCase.created_at.desc()))]
