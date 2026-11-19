"""The one current next action on an order; previous decisions stay in its audit."""
from datetime import datetime
from uuid import UUID
from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
from app.models.mixins import TimestampMixin

class LogisticsFollowUp(TimestampMixin, Base):
    __tablename__ = 'logistics_follow_up'
    __table_args__ = (Index('ix_logistics_follow_up_state_due', 'state', 'follow_up_at'),)
    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey('order_operation.id', ondelete='CASCADE'), primary_key=True)
    owner_user_id: Mapped[int | None] = mapped_column(ForeignKey('auth_user.id', ondelete='SET NULL'), nullable=True, index=True)
    next_action: Mapped[str] = mapped_column(Text, nullable=False)
    follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    state: Mapped[str] = mapped_column(String(20), default='open', nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    updated_by: Mapped[str] = mapped_column(String(255), nullable=False)
