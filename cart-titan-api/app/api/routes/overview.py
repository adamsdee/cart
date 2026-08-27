from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_permission
from app.services.operations import (
    can_access_logistics_workspace,
    can_access_orders_workspace,
    get_overdue_summary,
    list_deliveries_queue,
    list_orders_queue,
)
from app.services.token_auth import AuthContext

router = APIRouter(prefix="/overview", tags=["overview"])


@router.get("")
def overview(
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("queue.read")),
) -> dict:
    order_buckets = []
    if can_access_orders_workspace(auth):
        order_buckets, _, _, _, _ = list_orders_queue(db, auth=auth, bucket="needs_printing")

    delivery_buckets = []
    if can_access_logistics_workspace(auth):
        delivery_buckets, _, _, _, _ = list_deliveries_queue(db, auth=auth, bucket="ready")

    order_counts = {row.key: row.count for row in order_buckets}
    delivery_counts = {row.key: row.count for row in delivery_buckets}
    return {
        "ready_to_pack": order_counts.get("ready_to_pack", 0),
        "picked": order_counts.get("picked", 0),
        "ready": order_counts.get("ready", 0),
        "in_progress": delivery_counts.get("in_progress", 0),
        "needs_attention": delivery_counts.get("needs_attention", 0) + order_counts.get("needs_resolution", 0),
        "overdue_summary": get_overdue_summary(db, auth=auth),
    }
