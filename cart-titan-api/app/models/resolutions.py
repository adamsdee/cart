from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from datetime import datetime

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, LargeBinary, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class ResolutionCase(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resolution_case"
    __table_args__ = (Index("ix_resolution_case_order_status", "order_operation_id", "current_status"),)

    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id", ondelete="CASCADE"), nullable=False)
    resolution_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resolution_stage: Mapped[str] = mapped_column(String(64), nullable=False)
    current_status: Mapped[str] = mapped_column(String(64), nullable=False)
    requested_by_actor_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    requested_by_actor_role: Mapped[str | None] = mapped_column(String(120), nullable=True)
    request_source: Mapped[str] = mapped_column(String(80), nullable=False)
    request_channel: Mapped[str] = mapped_column(String(80), nullable=False)
    request_reason_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    request_reason_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    approved_by_actor_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_by_actor_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    customer_visible_outcome: Mapped[str | None] = mapped_column(String(255), nullable=True)
    stock_effect_mode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    financial_effect_mode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    linked_follow_on_operation_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    external_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    decision_json: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)


class ResolutionItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resolution_item"

    resolution_case_id: Mapped[UUID] = mapped_column(ForeignKey("resolution_case.id", ondelete="CASCADE"), nullable=False)
    order_operation_line_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("order_operation_line.id", ondelete="SET NULL"),
        nullable=True,
    )
    product_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sku_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity_requested: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_approved: Mapped[int | None] = mapped_column(Integer, nullable=True)
    requested_outcome: Mapped[str] = mapped_column(String(80), nullable=False)
    replacement_product_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    replacement_sku_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    price_difference_mode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stock_effect_mode: Mapped[str | None] = mapped_column(String(64), nullable=True)


class ResolutionEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resolution_event"

    resolution_case_id: Mapped[UUID] = mapped_column(ForeignKey("resolution_case.id", ondelete="CASCADE"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    event_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(120), nullable=True)
    event_source: Mapped[str] = mapped_column(String(80), nullable=False)


class ResolutionExecutionEffect(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resolution_execution_effect"

    resolution_case_id: Mapped[UUID] = mapped_column(ForeignKey("resolution_case.id", ondelete="CASCADE"), nullable=False)
    effect_type: Mapped[str] = mapped_column(String(80), nullable=False)
    effect_status: Mapped[str] = mapped_column(String(64), nullable=False)
    target_system: Mapped[str] = mapped_column(String(80), nullable=False)
    target_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_payload_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    response_payload_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class PaymentTransactionSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "payment_transaction_snapshot"
    __table_args__ = (Index("ix_payment_transaction_snapshot_order_operation_id", "order_operation_id"),)

    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id", ondelete="CASCADE"), nullable=False)
    payment_provider_code: Mapped[str] = mapped_column(String(80), nullable=False)
    payment_method_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    provider_transaction_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    provider_payment_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    channel_transaction_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    merchant_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    amount_authorized: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    amount_captured: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency_code: Mapped[str] = mapped_column(String(16), nullable=False)
    payment_status: Mapped[str] = mapped_column(String(64), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(64), nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_source: Mapped[str | None] = mapped_column(String(80), nullable=True)
    raw_reference_snapshot_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class ResolutionFinancialReceipt(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Private documentary evidence; no bank or gateway verification is implied."""
    __tablename__ = "resolution_financial_receipt"
    __table_args__ = (CheckConstraint("purpose IN ('refund', 'additional_payment')", name="ck_resolution_financial_receipt_purpose"),)

    resolution_case_id: Mapped[UUID] = mapped_column(ForeignKey("resolution_case.id", ondelete="RESTRICT"), unique=True, nullable=False)
    decision_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), default="refund", server_default="refund", nullable=False)
    bank_name: Mapped[str] = mapped_column(String(120), nullable=False)
    transaction_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    transaction_identity: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(16), nullable=False)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confirmed_by: Mapped[str] = mapped_column(String(255), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(80), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    file_payload: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
    odoo_journal_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
