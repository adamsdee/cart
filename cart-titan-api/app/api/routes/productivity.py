from __future__ import annotations

from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_permission
from app.schemas.productivity import ProductivityKpiListResponse, ProductivityKpiResponse, ProductivityKpiUpdateRequest, ProductivitySummaryResponse
from app.services.productivity import (
    get_productivity_summary,
    list_productivity_kpis,
    list_productivity_metric_definitions,
    set_productivity_kpi,
)
from app.services.token_auth import AuthContext

router = APIRouter(prefix="/productivity", tags=["productivity"])


@router.get("/kpis", response_model=ProductivityKpiListResponse)
def productivity_kpis(
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("productivity.read")),
) -> ProductivityKpiListResponse:
    return ProductivityKpiListResponse(metrics=list_productivity_metric_definitions(), kpis=list_productivity_kpis(db))


@router.put("/kpis/{team_code}/{metric_code}", response_model=ProductivityKpiResponse)
def productivity_kpi_update(
    team_code: str,
    metric_code: str,
    payload: ProductivityKpiUpdateRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("productivity.manage")),
) -> ProductivityKpiResponse:
    return set_productivity_kpi(
        db,
        auth=auth,
        team_code=team_code,
        metric_code=metric_code,
        target_value=payload.target_value,
        period_code=payload.period_code,
        is_active=payload.is_active,
        notes=payload.notes,
    )


@router.get("/summary", response_model=ProductivitySummaryResponse)
def productivity_summary(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("productivity.read")),
) -> ProductivitySummaryResponse:
    today = datetime.now(UTC).date()
    return get_productivity_summary(db, start_date=start_date or today, end_date=end_date or today)
