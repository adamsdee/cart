from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.operations import FulfillmentEvent
from app.models.productivity import ProductivityKpi
from app.schemas.productivity import (
    ProductivityActorMetricResponse,
    ProductivityActorResponse,
    ProductivityKpiResponse,
    ProductivityMetricDefinition,
    ProductivityMetricSummaryResponse,
    ProductivitySummaryResponse,
    ProductivityTeamSummaryResponse,
)
from app.services.token_auth import AuthContext


@dataclass(frozen=True)
class ProductivityMetric:
    team_code: str
    team_label: str
    metric_code: str
    metric_label: str
    event_types: tuple[str, ...]


PRODUCTIVITY_METRICS: tuple[ProductivityMetric, ...] = (
    ProductivityMetric("order_processing", "Order Processing", "slips_printed", "Slips printed", ("slip_printed", "slip_reprinted")),
    ProductivityMetric("order_processing", "Order Processing", "orders_picked", "Orders picked", ("order_picked",)),
    ProductivityMetric("order_processing", "Order Processing", "qc_passed", "QC passed", ("qc_passed",)),
    ProductivityMetric("logistics", "Logistics", "providers_assigned", "Providers assigned", ("provider_assigned",)),
    ProductivityMetric("logistics", "Logistics", "handovers_recorded", "Handovers recorded", ("handover_recorded", "pickup_completed")),
    ProductivityMetric("logistics", "Logistics", "delivery_updates", "Delivery updates", ("provider_status_updated",)),
    ProductivityMetric("logistics", "Logistics", "delivery_costs_recorded", "Delivery costs recorded", ("actual_delivery_cost_recorded",)),
)

_METRICS_BY_TEAM_AND_CODE = {(metric.team_code, metric.metric_code): metric for metric in PRODUCTIVITY_METRICS}


def list_productivity_kpis(db: Session) -> list[ProductivityKpiResponse]:
    persisted = _kpi_map(db)
    return [_serialize_kpi(metric, persisted.get((metric.team_code, metric.metric_code))) for metric in PRODUCTIVITY_METRICS]


def list_productivity_metric_definitions() -> list[ProductivityMetricDefinition]:
    return [
        ProductivityMetricDefinition(
            team_code=metric.team_code,
            team_label=metric.team_label,
            metric_code=metric.metric_code,
            metric_label=metric.metric_label,
            event_types=list(metric.event_types),
        )
        for metric in PRODUCTIVITY_METRICS
    ]


def set_productivity_kpi(
    db: Session,
    *,
    auth: AuthContext,
    team_code: str,
    metric_code: str,
    target_value: Decimal,
    period_code: str,
    is_active: bool,
    notes: str | None,
) -> ProductivityKpiResponse:
    metric = _require_metric(team_code, metric_code)
    normalized_period = period_code.strip().lower()
    if normalized_period != "daily":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="only daily KPI targets are supported")
    row = db.scalar(
        select(ProductivityKpi).where(
            ProductivityKpi.team_code == team_code,
            ProductivityKpi.metric_code == metric_code,
        )
    )
    if row is None:
        row = ProductivityKpi(team_code=team_code, metric_code=metric_code, target_value=target_value, period_code="daily")
        db.add(row)
    row.target_value = target_value
    row.period_code = "daily"
    row.is_active = is_active
    row.updated_by = auth.email
    row.notes = notes.strip() if notes else None
    db.commit()
    db.refresh(row)
    return _serialize_kpi(metric, row)


def get_productivity_summary(db: Session, *, start_date: date, end_date: date) -> ProductivitySummaryResponse:
    if end_date < start_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="end_date must be on or after start_date")
    day_count = (end_date - start_date).days + 1
    if day_count > 93:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="date range cannot exceed 93 days")

    start_at = datetime.combine(start_date, time.min, tzinfo=UTC)
    end_at = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=UTC)
    event_to_metric = {event_type: metric for metric in PRODUCTIVITY_METRICS for event_type in metric.event_types}
    event_types = tuple(event_to_metric)
    rows = db.execute(
        select(
            FulfillmentEvent.event_type,
            FulfillmentEvent.actor_ref,
            func.count(FulfillmentEvent.id),
        )
        .where(
            FulfillmentEvent.occurred_at >= start_at,
            FulfillmentEvent.occurred_at < end_at,
            FulfillmentEvent.actor_type == "user",
            FulfillmentEvent.actor_ref.is_not(None),
            FulfillmentEvent.event_type.in_(event_types),
        )
        .group_by(FulfillmentEvent.event_type, FulfillmentEvent.actor_ref)
    ).all()

    team_metric_counts: dict[tuple[str, str], int] = {}
    actor_metric_counts: dict[str, dict[tuple[str, str], int]] = {}
    for event_type, actor_ref, count in rows:
        metric = event_to_metric[event_type]
        key = (metric.team_code, metric.metric_code)
        team_metric_counts[key] = team_metric_counts.get(key, 0) + int(count)
        actor_counts = actor_metric_counts.setdefault(str(actor_ref), {})
        actor_counts[key] = actor_counts.get(key, 0) + int(count)

    persisted = _kpi_map(db)
    teams: list[ProductivityTeamSummaryResponse] = []
    for team_code, team_label in _team_order():
        metrics = [metric for metric in PRODUCTIVITY_METRICS if metric.team_code == team_code]
        metric_summaries = [
            _build_metric_summary(metric, persisted.get((metric.team_code, metric.metric_code)), team_metric_counts.get((metric.team_code, metric.metric_code), 0), day_count)
            for metric in metrics
        ]
        actor_rows = _build_actor_rows(team_code, metrics, actor_metric_counts)
        teams.append(
            ProductivityTeamSummaryResponse(
                team_code=team_code,
                team_label=team_label,
                total_actions=sum(row.actual_value for row in metric_summaries),
                metrics=metric_summaries,
                actors=actor_rows,
            )
        )
    return ProductivitySummaryResponse(start_date=start_date, end_date=end_date, day_count=day_count, teams=teams)


def _build_metric_summary(metric: ProductivityMetric, kpi: ProductivityKpi | None, actual_value: int, day_count: int) -> ProductivityMetricSummaryResponse:
    target_value = kpi.target_value if kpi and kpi.is_active else Decimal("0")
    target_for_range = target_value * Decimal(day_count)
    attainment_percent = None
    if target_for_range > 0:
        attainment_percent = (Decimal(actual_value) / target_for_range * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return ProductivityMetricSummaryResponse(
        metric_code=metric.metric_code,
        metric_label=metric.metric_label,
        actual_value=actual_value,
        target_value=target_value,
        period_code=kpi.period_code if kpi else "daily",
        target_for_range=target_for_range,
        attainment_percent=attainment_percent,
    )


def _build_actor_rows(
    team_code: str,
    metrics: list[ProductivityMetric],
    actor_metric_counts: dict[str, dict[tuple[str, str], int]],
) -> list[ProductivityActorResponse]:
    metric_keys = {(metric.team_code, metric.metric_code) for metric in metrics}
    rows: list[ProductivityActorResponse] = []
    for actor_ref, counts in actor_metric_counts.items():
        total = sum(count for key, count in counts.items() if key in metric_keys)
        if total <= 0:
            continue
        rows.append(
            ProductivityActorResponse(
                actor_ref=actor_ref,
                total_actions=total,
                metrics=[
                    ProductivityActorMetricResponse(
                        metric_code=metric.metric_code,
                        metric_label=metric.metric_label,
                        actual_value=counts.get((team_code, metric.metric_code), 0),
                    )
                    for metric in metrics
                ],
            )
        )
    return sorted(rows, key=lambda row: (-row.total_actions, row.actor_ref.lower()))


def _serialize_kpi(metric: ProductivityMetric, row: ProductivityKpi | None) -> ProductivityKpiResponse:
    return ProductivityKpiResponse(
        id=row.id if row else None,
        team_code=metric.team_code,
        team_label=metric.team_label,
        metric_code=metric.metric_code,
        metric_label=metric.metric_label,
        target_value=row.target_value if row else Decimal("0"),
        period_code=row.period_code if row else "daily",
        is_active=row.is_active if row else True,
        updated_by=row.updated_by if row else None,
        notes=row.notes if row else None,
    )


def _kpi_map(db: Session) -> dict[tuple[str, str], ProductivityKpi]:
    return {
        (row.team_code, row.metric_code): row
        for row in db.scalars(select(ProductivityKpi).order_by(ProductivityKpi.team_code.asc(), ProductivityKpi.metric_code.asc()))
    }


def _require_metric(team_code: str, metric_code: str) -> ProductivityMetric:
    metric = _METRICS_BY_TEAM_AND_CODE.get((team_code, metric_code))
    if metric is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown productivity metric")
    return metric


def _team_order() -> list[tuple[str, str]]:
    seen: dict[str, str] = {}
    for metric in PRODUCTIVITY_METRICS:
        seen.setdefault(metric.team_code, metric.team_label)
    return list(seen.items())
