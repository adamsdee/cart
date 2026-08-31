from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class ProductivityMetricDefinition(BaseModel):
    team_code: str
    team_label: str
    metric_code: str
    metric_label: str
    event_types: list[str]
    calculation: str | None = None
    target_label: str | None = None
    weight_percent: Decimal | None = None
    measurement_mode: str = "automatic"


class ProductivityKpiUpdateRequest(BaseModel):
    target_value: Decimal = Field(ge=0)
    period_code: str = "daily"
    is_active: bool = True
    notes: str | None = None


class ProductivityKpiResponse(BaseModel):
    id: UUID | None = None
    team_code: str
    team_label: str
    metric_code: str
    metric_label: str
    calculation: str | None = None
    target_label: str | None = None
    weight_percent: Decimal | None = None
    measurement_mode: str = "automatic"
    target_value: Decimal
    period_code: str
    is_active: bool
    updated_by: str | None = None
    notes: str | None = None


class ProductivityKpiListResponse(BaseModel):
    metrics: list[ProductivityMetricDefinition]
    kpis: list[ProductivityKpiResponse]


class ProductivityActorMetricResponse(BaseModel):
    metric_code: str
    metric_label: str
    actual_value: int


class ProductivityActorResponse(BaseModel):
    actor_ref: str
    total_actions: int
    metrics: list[ProductivityActorMetricResponse]


class ProductivityMetricSummaryResponse(BaseModel):
    metric_code: str
    metric_label: str
    actual_value: int
    target_value: Decimal
    period_code: str
    target_for_range: Decimal
    attainment_percent: Decimal | None


class ProductivityTeamSummaryResponse(BaseModel):
    team_code: str
    team_label: str
    total_actions: int
    metrics: list[ProductivityMetricSummaryResponse]
    actors: list[ProductivityActorResponse]


class ProductivitySummaryResponse(BaseModel):
    start_date: date
    end_date: date
    day_count: int
    teams: list[ProductivityTeamSummaryResponse]
