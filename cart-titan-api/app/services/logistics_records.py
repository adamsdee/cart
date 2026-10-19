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
