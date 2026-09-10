from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_permission
from app.services.operations import (
    get_overview_queue_counts,
    get_overdue_summary,
    get_route_breakdown,
)
from app.services.token_auth import AuthContext

router = APIRouter(prefix="/overview", tags=["overview"])


@router.get("")
def overview(
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("queue.read")),
) -> dict:
    queue_counts = get_overview_queue_counts(db, auth=auth)
    return {
        **queue_counts,
        "overdue_summary": get_overdue_summary(db, auth=auth),
        "route_breakdown": get_route_breakdown(db, auth=auth),
    }
