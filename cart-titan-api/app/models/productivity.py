from __future__ import annotations

from decimal import Decimal

from sqlalchemy import Boolean, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class ProductivityKpi(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "productivity_kpi"
    __table_args__ = (UniqueConstraint("team_code", "metric_code", name="uq_productivity_kpi_team_metric"),)

    team_code: Mapped[str] = mapped_column(String(80), nullable=False)
    metric_code: Mapped[str] = mapped_column(String(120), nullable=False)
    target_value: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    period_code: Mapped[str] = mapped_column(String(40), nullable=False, default="daily")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
