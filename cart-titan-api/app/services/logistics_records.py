"""Small, audited updates to physical shipment records."""
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.operations import FulfillmentEvent
from app.services.operations import _require_operation_context
from app.services.token_auth import AuthContext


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
    return context.operation.current_status in {"returned", "delivery_exception"} and any(
        row.handover_mode == "provider_dispatch" and row.handover_party_type == "provider"
        and row.handover_status == "completed" for row in context.handovers
    )


def receive_return(db: Session, *, auth: AuthContext, order_id: UUID,
                   physically_received: bool, condition: str, reason: str) -> None:
    from sqlalchemy import select
    from app.services.operations import _transition_operation

    reason = reason.strip()
    if physically_received is not True or not reason or condition not in {"intact", "damaged", "items_missing"}:
        raise HTTPException(status_code=422, detail="Confirm physical receipt, parcel condition and the return reason")
    context = _require_operation_context(db, order_id, lock=True)
    note = f"Received back at BuyBetter. Condition: {condition.replace('_', ' ')}. Reason: {reason}"
    prior = db.scalar(select(FulfillmentEvent).where(FulfillmentEvent.order_operation_id == order_id,
        FulfillmentEvent.event_type == "returned_parcel_received"))
    if prior:
        if context.operation.current_status == "returned_complete" and prior.note == note:
            return
        raise HTTPException(status_code=409, detail="This parcel already has a return receipt. Review its audit history.")
    if not can_receive_return(context):
        raise HTTPException(status_code=409, detail="A dispatched parcel must be reported returned or in a delivery exception before recording its receipt")
    _transition_operation(db, context.operation, "returned_complete", "returned_parcel_received", auth.email, note)
    db.commit()
