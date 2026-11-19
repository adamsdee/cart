"""Small, audited updates to physical shipment records."""
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.operations import FulfillmentEvent
from app.services.operations import _require_operation_context
from app.services.token_auth import AuthContext
from app.services.fulfillment_attempts import current_events


def record_waybill(db: Session, *, auth: AuthContext, order_id: UUID, assignment_id: UUID,
                   reference: str, expected_reference: str | None, note: str | None) -> None:
    reference = reference.strip()
    if not reference:
        raise HTTPException(status_code=422, detail="Enter the carrier waybill number")
    context = _require_operation_context(db, order_id, lock=True)
    assignment = context.assignments[0] if context.assignments else None
    if assignment is None or assignment.id != assignment_id:
        raise HTTPException(status_code=409, detail="The carrier assignment changed. Refresh this order before saving its waybill.")
    current = assignment.provider_reference or None
    if current == reference:
        return
    if current != (expected_reference or None):
        raise HTTPException(status_code=409, detail="Someone changed this waybill. Refresh the order and check the current reference.")
    if current and not (note or "").strip():
        raise HTTPException(status_code=422, detail="Explain why the existing waybill needs correcting")
    assignment.provider_reference = reference
    context.operation.latest_operational_event_at = datetime.now(UTC)
    db.add(FulfillmentEvent(order_operation_id=order_id, event_type="waybill_recorded",
        from_status=context.operation.current_status, to_status=context.operation.current_status,
        actor_type="user", actor_ref=auth.email,
        note=f"{assignment.provider_code}: {current or 'Not recorded'} → {reference}. {(note or '').strip()}"))
    db.commit()


def can_receive_return(context) -> bool:
    failed = context.operation.current_status in {"returned", "delivery_exception"} or (
        context.operation.current_status in {"needs_resolution", "needs_reconciliation"} and bool(context.provider_updates)
        and context.provider_updates[0].mapped_internal_status in {"returned", "delivery_exception"})
    return failed and any(
        row.handover_mode == "provider_dispatch" and row.handover_party_type == "provider"
        and row.handover_status == "completed" for row in context.handovers
    )


def can_report_failed(context) -> bool:
    dispatched = any(row.handover_mode == "provider_dispatch" and row.handover_status == "completed" for row in context.handovers)
    status = context.operation.current_status
    last_physical = next((row.mapped_internal_status for row in context.provider_updates
        if row.mapped_internal_status in {"in_progress", "delivered", "delivery_exception", "returned"}), None)
    return bool(dispatched and context.assignments and (status == "in_progress" or
        (status in {"needs_resolution", "needs_reconciliation"} and last_physical in {None, "in_progress"})))


def receive_return(db: Session, *, auth: AuthContext, order_id: UUID,
                   physically_received: bool, condition: str, reason: str, commit: bool = True, expected_attempt: int | None = None) -> None:
    from sqlalchemy import select
    from app.services.operations import _transition_operation

    reason = reason.strip()
    if physically_received is not True or not reason or condition not in {"intact", "damaged", "items_missing"}:
        raise HTTPException(status_code=422, detail="Confirm physical receipt, parcel condition and the return reason")
    context = _require_operation_context(db, order_id, lock=True)
    if (expected_attempt is not None and expected_attempt != context.operation.attempt_number) or (context.operation.attempt_started_at is not None and expected_attempt is None):
        raise HTTPException(409, "The delivery attempt changed. Refresh before confirming this return.")
    note = f"Received back at BuyBetter. Condition: {condition.replace('_', ' ')}. Reason: {reason}"
    prior = db.scalar(select(FulfillmentEvent).where(FulfillmentEvent.order_operation_id == order_id,
        FulfillmentEvent.event_type == "returned_parcel_received",
        *([FulfillmentEvent.occurred_at >= context.operation.attempt_started_at] if context.operation.attempt_started_at else [])))
    if prior:
        if context.operation.current_status == "returned_complete" and prior.note == note:
            return
        raise HTTPException(status_code=409, detail="This parcel already has a return receipt. Review its audit history.")
    if not can_receive_return(context):
        raise HTTPException(status_code=409, detail="A dispatched parcel must be reported returned or in a delivery exception before recording its receipt")
    if context.operation.current_status in {"needs_resolution", "needs_reconciliation"}:
        context.operation.latest_operational_event_at = datetime.now(UTC)
        db.add(FulfillmentEvent(order_operation_id=order_id, event_type="returned_parcel_received",
            from_status=context.operation.current_status, to_status="returned_complete", actor_type="user", actor_ref=auth.email, note=note))
    else:
        _transition_operation(db, context.operation, "returned_complete", "returned_parcel_received", auth.email, note)
    if commit:
        db.commit()
