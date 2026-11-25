"""Prepare imported test orders for sandbox workflow exercises."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.operations import OrderOperation


def map_unassigned_sandbox_orders(db: Session) -> int:
    """Fill test-only delivery fields without resetting progressed orders."""
    orders = db.scalars(select(OrderOperation).where(
        OrderOperation.storefront_code == "sandbox_import",
        OrderOperation.current_status == "needs_printing",
    )).all()
    changed = 0
    for order in orders:
        if not (order.delivery_area_code and order.state_code and order.coverage_code):
            order.delivery_area_code = order.delivery_area_code or "sandbox_area"
            order.state_code = order.state_code or "TEST"
            order.coverage_code = order.coverage_code or "sandbox"
            changed += 1
    return changed
