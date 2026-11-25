"""Release one test cancellation hold, preserving its audit history.

Revision ID: 20261125_0048
Revises: 20261122_0047
"""
from datetime import UTC, datetime

from alembic import op
from sqlalchemy import select
from sqlalchemy.orm import Session

revision = "20261125_0048"
down_revision = "20261122_0047"
branch_labels = None
depends_on = None


def upgrade():
    # This reference is an anonymized sandbox order, never a live order.
    from app.models.operations import FulfillmentEvent, OrderOperation
    from app.models.resolutions import ResolutionCase, ResolutionEvent

    with Session(bind=op.get_bind()) as db:
        order = db.scalar(select(OrderOperation).where(
            OrderOperation.storefront_code == "sandbox_import",
            OrderOperation.external_order_ref == "TEST-813A5EB36FEE90E1",
            OrderOperation.current_status == "finance_review",
        ))
        if order is None:
            return
        cases = db.scalars(select(ResolutionCase).where(
            ResolutionCase.order_operation_id == order.id,
            ResolutionCase.current_status.notin_(("closed", "rejected")),
        )).all()
        if len(cases) != 1 or cases[0].resolution_type != "cancellation" or cases[0].current_status != "requested":
            return
        now = datetime.now(UTC)
        case = cases[0]
        case.current_status = "rejected"
        case.rejected_by_actor_ref = "sandbox_reset"
        case.rejected_at = now
        db.add(ResolutionEvent(resolution_case_id=case.id, event_type="rejected",
            event_note="Sandbox test case released for the requested workflow exercise.",
            actor_ref="sandbox_reset", actor_role="head_ops", event_source="sandbox"))
        order.current_status = "needs_printing"
        order.delivery_area_code = order.delivery_area_code or "sandbox_area"
        order.state_code = order.state_code or "TEST"
        order.coverage_code = order.coverage_code or "sandbox"
        order.latest_operational_event_at = now
        db.add(FulfillmentEvent(order_operation_id=order.id, event_type="sandbox_reset",
            from_status="finance_review", to_status="needs_printing", actor_type="system",
            actor_ref="sandbox_reset", note="Released test cancellation hold for workflow practice.", occurred_at=now))
        db.flush()


def downgrade():
    # Audit events and user workflow changes must not be undone automatically.
    pass
