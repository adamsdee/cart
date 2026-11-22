from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


def json_column_default_list() -> list[str]:
    return []


class FulfillmentRoute(Base):
    __tablename__ = "fulfillment_route"

    route_code: Mapped[str] = mapped_column(String(120), primary_key=True)
    route_name: Mapped[str] = mapped_column(String(255), nullable=False)
    handover_mode: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_fulfillment_method_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    pickup_readiness_policy: Mapped[str] = mapped_column(String(80), nullable=False, default="immediate")
    requires_provider_assignment: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    requires_pickup_proof: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    requires_dispatch_proof: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

class Provider(TimestampMixin, Base):
    __tablename__ = "provider"

    provider_code: Mapped[str] = mapped_column(String(120), primary_key=True)
    provider_name: Mapped[str] = mapped_column(String(255), nullable=False)
    provider_mode: Mapped[str] = mapped_column(String(64), nullable=False)
    service_codes: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=json_column_default_list)
    coverage_codes: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=json_column_default_list)
    fulfillment_method_codes: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=json_column_default_list)
    contact_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(120), nullable=True)
    office_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    approval_status: Mapped[str] = mapped_column(String(64), nullable=False, default="draft")
    approval_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    submitted_for_approval_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_for_approval_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_updated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    pickup_integration_mode: Mapped[str] = mapped_column(String(64), nullable=False, default="none")
    delivery_integration_mode: Mapped[str] = mapped_column(String(64), nullable=False, default="none")
    pickup_integration_configured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    delivery_integration_configured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    integration_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    integration_last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    integration_status_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    supports_api: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    requires_manual_update: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_cost_policy: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ProviderContractDocument(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "provider_contract_document"

    provider_code: Mapped[str] = mapped_column(ForeignKey("provider.provider_code", ondelete="CASCADE"), nullable=False)
    document_type: Mapped[str] = mapped_column(String(80), nullable=False)
    file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    storage_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    storage_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    document_status: Mapped[str] = mapped_column(String(64), nullable=False, default="draft")
    uploaded_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class ProviderAllowedRoute(Base):
    __tablename__ = "provider_allowed_route"

    provider_code: Mapped[str] = mapped_column(ForeignKey("provider.provider_code", ondelete="CASCADE"), primary_key=True)
    route_code: Mapped[str] = mapped_column(
        ForeignKey("fulfillment_route.route_code", ondelete="CASCADE"),
        primary_key=True,
    )


class RouteProofPolicy(Base):
    __tablename__ = "route_proof_policy"

    route_code: Mapped[str] = mapped_column(
        ForeignKey("fulfillment_route.route_code", ondelete="CASCADE"),
        primary_key=True,
    )
    required_proof_types: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=json_column_default_list)
    optional_proof_types: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=json_column_default_list)
    minimum_required_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class FulfillmentLogicRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "fulfillment_logic_rule"

    rule_name: Mapped[str] = mapped_column(String(255), nullable=False)
    store_code: Mapped[str] = mapped_column(String(80), nullable=False)
    channel_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    scope_type: Mapped[str] = mapped_column(String(80), nullable=False)
    area_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    area_label: Mapped[str] = mapped_column(String(255), nullable=False)
    alias_texts: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=json_column_default_list)
    fulfillment_method_code: Mapped[str] = mapped_column(String(80), nullable=False)
    service_level_codes: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=json_column_default_list)
    available_day_codes: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=json_column_default_list)
    same_day_cutoff_time: Mapped[str | None] = mapped_column(String(32), nullable=True)
    use_lagos_fallback: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    pickup_location_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    pickup_location_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    provider_code: Mapped[str | None] = mapped_column(ForeignKey("provider.provider_code"), nullable=True)
    provider_location_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    provider_location_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    provider_location_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approval_status: Mapped[str] = mapped_column(String(64), nullable=False, default="draft")
    submitted_for_approval_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_for_approval_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_updated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class DeliveryPricingRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "delivery_pricing_rule"

    rule_name: Mapped[str] = mapped_column(String(255), nullable=False)
    store_code: Mapped[str] = mapped_column(String(80), nullable=False)
    channel_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    scope_type: Mapped[str] = mapped_column(String(80), nullable=False)
    area_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    area_label: Mapped[str] = mapped_column(String(255), nullable=False)
    fulfillment_method_code: Mapped[str] = mapped_column(String(80), nullable=False)
    service_level_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    customer_charge_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(16), nullable=False, default="NGN")
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    effective_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    free_delivery_threshold_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    approval_status: Mapped[str] = mapped_column(String(64), nullable=False, default="draft")
    submitted_for_approval_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_for_approval_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_updated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class DeliveryPricingChange(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "delivery_pricing_change"

    rule_id: Mapped[UUID] = mapped_column(ForeignKey("delivery_pricing_rule.id"), index=True, nullable=False)
    previous_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    new_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(16), nullable=False)
    changed_by: Mapped[str] = mapped_column(String(255), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DeliveryArea(TimestampMixin, UUIDPrimaryKeyMixin, Base):
    __tablename__ = "delivery_area"
    __table_args__ = (UniqueConstraint("store_code", "delivery_area_code", name="uq_delivery_area_store_code"),)

    delivery_area_code: Mapped[str] = mapped_column(String(120), nullable=False)
    store_code: Mapped[str] = mapped_column(String(80), nullable=False)
    state_code: Mapped[str] = mapped_column(String(32), nullable=False)
    city_label: Mapped[str] = mapped_column(String(255), nullable=False)
    zone_group_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class DeliveryAreaAlias(TimestampMixin, UUIDPrimaryKeyMixin, Base):
    __tablename__ = "delivery_area_alias"
    __table_args__ = (
        UniqueConstraint(
            "store_code",
            "delivery_area_code",
            "alias_text",
            name="uq_delivery_area_alias_store_code_area_alias",
        ),
    )

    store_code: Mapped[str] = mapped_column(String(80), nullable=False)
    delivery_area_code: Mapped[str] = mapped_column(String(120), nullable=False)
    alias_text: Mapped[str] = mapped_column(String(255), nullable=False)
    alias_type: Mapped[str] = mapped_column(String(80), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ReferenceState(TimestampMixin, UUIDPrimaryKeyMixin, Base):
    __tablename__ = "reference_state"
    __table_args__ = (UniqueConstraint("country_code", "state_code", name="uq_reference_state_country_state"),)

    country_code: Mapped[str] = mapped_column(String(8), nullable=False, default="NG")
    state_code: Mapped[str] = mapped_column(String(32), nullable=False)
    state_name: Mapped[str] = mapped_column(String(255), nullable=False)
    geopolitical_zone_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ReferenceLga(TimestampMixin, UUIDPrimaryKeyMixin, Base):
    __tablename__ = "reference_lga"
    __table_args__ = (UniqueConstraint("country_code", "state_code", "lga_code", name="uq_reference_lga_state_lga"),)

    country_code: Mapped[str] = mapped_column(String(8), nullable=False, default="NG")
    state_code: Mapped[str] = mapped_column(String(32), nullable=False)
    lga_code: Mapped[str] = mapped_column(String(120), nullable=False)
    lga_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class DeliveryAreaCoverage(TimestampMixin, UUIDPrimaryKeyMixin, Base):
    __tablename__ = "delivery_area_coverage"
    __table_args__ = (
        UniqueConstraint(
            "store_code",
            "delivery_area_code",
            "reference_lga_code",
            name="uq_delivery_area_coverage_store_area_lga",
        ),
    )

    store_code: Mapped[str] = mapped_column(String(80), nullable=False)
    delivery_area_code: Mapped[str] = mapped_column(String(120), nullable=False)
    reference_lga_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    visible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    serviceable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    source_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class DeliveryRouteEligibility(TimestampMixin, UUIDPrimaryKeyMixin, Base):
    __tablename__ = "delivery_route_eligibility"

    store_code: Mapped[str] = mapped_column(String(80), nullable=False)
    channel_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    delivery_area_code: Mapped[str] = mapped_column(String(120), nullable=False)
    fulfillment_method_code: Mapped[str] = mapped_column(String(80), nullable=False)
    service_level_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    is_allowed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retired_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    supersedes_rule_id: Mapped[UUID | None] = mapped_column(ForeignKey("delivery_route_eligibility.id"), nullable=True)
    source_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class DeliveryFallbackRule(TimestampMixin, UUIDPrimaryKeyMixin, Base):
    __tablename__ = "delivery_fallback_rule"

    store_code: Mapped[str] = mapped_column(String(80), nullable=False)
    channel_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    state_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    geopolitical_zone_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    fulfillment_method_code: Mapped[str] = mapped_column(String(80), nullable=False)
    service_level_code: Mapped[str] = mapped_column(String(80), nullable=False)
    customer_charge_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(16), nullable=False, default="NGN")
    requires_unresolved_area: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retired_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    supersedes_rule_id: Mapped[UUID | None] = mapped_column(ForeignKey("delivery_fallback_rule.id"), nullable=True)
    source_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class SameDayEligibilityPolicy(TimestampMixin, UUIDPrimaryKeyMixin, Base):
    __tablename__ = "same_day_eligibility_policy"

    store_code: Mapped[str] = mapped_column(String(80), nullable=False)
    channel_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    service_level_code: Mapped[str] = mapped_column(String(80), nullable=False)
    timezone_name: Mapped[str] = mapped_column(String(120), nullable=False)
    weekday_numbers: Mapped[list[int]] = mapped_column(JSON, nullable=False, default=list)
    cutoff_time_local: Mapped[str] = mapped_column(String(32), nullable=False)
    effective_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retired_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    supersedes_rule_id: Mapped[UUID | None] = mapped_column(ForeignKey("same_day_eligibility_policy.id"), nullable=True)
    source_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class DeliveryPriceRule(TimestampMixin, UUIDPrimaryKeyMixin, Base):
    __tablename__ = "delivery_price_rule"

    store_code: Mapped[str] = mapped_column(String(80), nullable=False)
    channel_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    delivery_area_code: Mapped[str] = mapped_column(String(120), nullable=False)
    fulfillment_method_code: Mapped[str] = mapped_column(String(80), nullable=False)
    service_level_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    customer_charge_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(16), nullable=False, default="NGN")
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    effective_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retired_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    supersedes_rule_id: Mapped[UUID | None] = mapped_column(ForeignKey("delivery_price_rule.id"), nullable=True)
    source_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class FreeDeliveryPolicy(TimestampMixin, UUIDPrimaryKeyMixin, Base):
    __tablename__ = "free_delivery_policy"

    store_code: Mapped[str] = mapped_column(String(80), nullable=False)
    channel_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    policy_name: Mapped[str] = mapped_column(String(255), nullable=False, default="Free delivery threshold")
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    threshold_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    destination_scope: Mapped[str] = mapped_column(String(24), default="lagos", server_default="lagos", nullable=False)
    discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("100"), server_default="100", nullable=False)
    subtotal_basis: Mapped[str] = mapped_column(String(24), default="legacy_fallback", server_default="legacy_fallback", nullable=False)
    end_exclusive: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(16), nullable=False, default="NGN")
    effective_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class DeliveryQuoteAudit(TimestampMixin, UUIDPrimaryKeyMixin, Base):
    __tablename__ = "delivery_quote_audit"

    store_code: Mapped[str] = mapped_column(String(80), nullable=False)
    channel_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    delivery_area_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    fulfillment_method_code: Mapped[str] = mapped_column(String(80), nullable=False)
    service_level_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    normalized_status: Mapped[str] = mapped_column(String(64), nullable=False)
    normalized_customer_charge_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    normalized_matched_source: Mapped[str | None] = mapped_column(String(80), nullable=True)
    normalized_reason_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    legacy_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    legacy_customer_charge_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    legacy_matched_source: Mapped[str | None] = mapped_column(String(80), nullable=True)
    legacy_reason_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    mismatch_detected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mismatch_fields: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)


class IntegrationSetting(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "integration_setting"
    __table_args__ = (UniqueConstraint("connection_code", name="uq_integration_setting_connection_code"),)

    connection_code: Mapped[str] = mapped_column(String(120), nullable=False)
    connection_name: Mapped[str] = mapped_column(String(255), nullable=False)
    store_code: Mapped[str] = mapped_column(String(80), nullable=False)
    purpose_code: Mapped[str] = mapped_column(String(120), nullable=False)
    purpose_label: Mapped[str] = mapped_column(String(255), nullable=False)
    update_method: Mapped[str] = mapped_column(String(80), nullable=False)
    status_code: Mapped[str] = mapped_column(String(80), nullable=False)
    backend_secret_configured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    integration_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    provider_code: Mapped[str | None] = mapped_column(ForeignKey("provider.provider_code"), nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approval_status: Mapped[str] = mapped_column(String(64), nullable=False, default="draft")
    submitted_for_approval_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_for_approval_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_updated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class OrderOperation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "order_operation"
    __table_args__ = (
        UniqueConstraint("active_attempt_key", name="uq_order_operation_active_attempt_key"),
        Index("ix_order_operation_status_latest", "current_status", "latest_operational_event_at", "created_at"),
        Index("ix_order_operation_placed_at", "placed_at"),
        Index("ix_order_operation_route_code", "route_code"),
        Index("ix_order_operation_service_level_code", "service_level_code"),
    )

    external_order_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    storefront_code: Mapped[str] = mapped_column(String(80), nullable=False)
    channel_code: Mapped[str] = mapped_column(String(80), nullable=False)
    route_code: Mapped[str] = mapped_column(ForeignKey("fulfillment_route.route_code"), nullable=False)
    service_level_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    coverage_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    delivery_area_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    pickup_location_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    pickup_location_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    same_day_policy_version_used: Mapped[UUID | None] = mapped_column(
        ForeignKey("same_day_eligibility_policy.id"),
        nullable=True,
    )
    current_status: Mapped[str] = mapped_column(String(64), nullable=False)
    payment_state: Mapped[str] = mapped_column(String(64), nullable=False)
    is_actionable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    customer_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    customer_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    customer_phone: Mapped[str | None] = mapped_column(String(120), nullable=True)
    customer_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    delivery_address_line_1: Mapped[str | None] = mapped_column(String(255), nullable=True)
    delivery_address_line_2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    delivery_city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    delivery_state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    delivery_postcode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    delivery_country: Mapped[str | None] = mapped_column(String(32), nullable=True)
    currency_code: Mapped[str] = mapped_column(String(16), nullable=False)
    order_total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    checkout_delivery_charge_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    reconciliation_block_reasons: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=json_column_default_list)
    source_charge_breakdown: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    refund_source_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    zero_value_exception_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    approved_zero_value_exception: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    zero_value_exception_reason_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    zero_value_exception_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    zero_value_exception_approved_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    zero_value_exception_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    placed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payment_cleared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    latest_operational_event_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    odoo_sale_order_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    odoo_delivery_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    active_attempt_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    attempt_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fulfillment_override: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class OrderOperationLine(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "order_operation_line"
    __table_args__ = (Index("ix_order_operation_line_order_operation_id", "order_operation_id"),)

    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id", ondelete="CASCADE"), nullable=False)
    external_line_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    product_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    barcode: Mapped[str | None] = mapped_column(String(255), nullable=True)
    alternate_barcodes: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    sku: Mapped[str] = mapped_column(String(255), nullable=False)
    product_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    variant_name_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    quantity_ordered: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    requires_qc_attention: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class FulfillmentEvent(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "fulfillment_event"
    __table_args__ = (Index("ix_fulfillment_event_order_operation_id", "order_operation_id"),)

    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id", ondelete="CASCADE"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    actor_type: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)


class QualityCheck(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "quality_check"
    __table_args__ = (Index("ix_quality_check_order_operation_id", "order_operation_id"),)

    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id", ondelete="CASCADE"), nullable=False)
    qc_result: Mapped[str] = mapped_column(String(64), nullable=False)
    qc_reason_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    qc_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    checked_by: Mapped[str] = mapped_column(String(255), nullable=False)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ProviderAssignment(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "provider_assignment"
    __table_args__ = (Index("ix_provider_assignment_order_operation_id", "order_operation_id"),)

    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id", ondelete="CASCADE"), nullable=False)
    provider_code: Mapped[str] = mapped_column(ForeignKey("provider.provider_code"), nullable=False)
    provider_mode: Mapped[str] = mapped_column(String(64), nullable=False)
    assignment_status: Mapped[str] = mapped_column(String(64), nullable=False)
    assigned_by: Mapped[str] = mapped_column(String(255), nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    estimated_delivery_cost_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    actual_delivery_cost_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    actual_delivery_cost_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class ProviderStatusUpdate(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "provider_status_update"
    __table_args__ = (Index("ix_provider_status_update_order_operation_id", "order_operation_id"),)

    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id", ondelete="CASCADE"), nullable=False)
    provider_assignment_id: Mapped[UUID] = mapped_column(
        ForeignKey("provider_assignment.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider_code: Mapped[str] = mapped_column(ForeignKey("provider.provider_code"), nullable=False)
    update_source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    submitted_by_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    submitted_by_display: Mapped[str | None] = mapped_column(String(255), nullable=True)
    provider_status_code: Mapped[str] = mapped_column(String(80), nullable=False)
    mapped_internal_status: Mapped[str] = mapped_column(String(64), nullable=False)
    status_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    actual_delivery_cost_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)


class ProviderOrderSubmission(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "provider_order_submission"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_provider_order_submission_idempotency_key"),
        Index("ix_provider_order_submission_order_provider", "order_operation_id", "provider_code"),
    )

    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id", ondelete="CASCADE"), nullable=False)
    provider_code: Mapped[str] = mapped_column(ForeignKey("provider.provider_code"), nullable=False)
    provider_location_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    provider_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    submission_status: Mapped[str] = mapped_column(String(64), nullable=False, default="pending")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    request_payload_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    response_payload_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_by: Mapped[str] = mapped_column(String(255), nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)
    last_attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    execution_token: Mapped[str | None] = mapped_column(String(32), nullable=True)
    execution_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationHandoff(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Committed Cart intent awaiting durable acceptance by Ymir."""
    __tablename__ = "notification_handoff"

    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id"), index=True, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True, nullable=False)
    lease_token: Mapped[str | None] = mapped_column(String(32), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class HandoverRecord(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "handover_record"
    __table_args__ = (Index("ix_handover_record_order_operation_id", "order_operation_id"),)

    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id", ondelete="CASCADE"), nullable=False)
    handover_mode: Mapped[str] = mapped_column(String(64), nullable=False)
    handover_party_type: Mapped[str] = mapped_column(String(64), nullable=False)
    handover_party_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    handover_status: Mapped[str] = mapped_column(String(64), nullable=False)
    handed_over_by: Mapped[str] = mapped_column(String(255), nullable=False)
    handed_over_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class FulfillmentProof(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "fulfillment_proof"

    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id", ondelete="CASCADE"), nullable=False)
    handover_record_id: Mapped[UUID | None] = mapped_column(ForeignKey("handover_record.id", ondelete="SET NULL"), nullable=True)
    proof_type: Mapped[str] = mapped_column(String(80), nullable=False)
    proof_status: Mapped[str] = mapped_column(String(64), nullable=False)
    proof_value_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    proof_asset_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    captured_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class OrderFeedbackRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "order_feedback_request"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_order_feedback_request_token_hash"),
        Index("ix_order_feedback_request_order_operation_id", "order_operation_id"),
    )

    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id", ondelete="CASCADE"), nullable=False)
    trigger_event_type: Mapped[str] = mapped_column(String(80), nullable=False, default="manual")
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    public_url: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(64), nullable=False, default="created")
    send_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notification_id: Mapped[UUID | None] = mapped_column(nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class OrderFeedbackResponse(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "order_feedback_response"
    __table_args__ = (
        UniqueConstraint("feedback_request_id", name="uq_order_feedback_response_request"),
        Index("ix_order_feedback_response_order_operation_id", "order_operation_id"),
    )

    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id", ondelete="CASCADE"), nullable=False)
    feedback_request_id: Mapped[UUID] = mapped_column(
        ForeignKey("order_feedback_request.id", ondelete="CASCADE"),
        nullable=False,
    )
    overall_rating: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    order_quality_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    packaging_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    item_accuracy_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    issue_category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    needs_followup: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)
    customer_user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    customer_ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)


class OrderFeedbackMedia(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "order_feedback_media"
    __table_args__ = (
        Index("ix_order_feedback_media_feedback_request_id", "feedback_request_id"),
        Index("ix_order_feedback_media_feedback_response_id", "feedback_response_id"),
        Index("ix_order_feedback_media_order_operation_id", "order_operation_id"),
    )

    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id", ondelete="CASCADE"), nullable=False)
    feedback_request_id: Mapped[UUID] = mapped_column(ForeignKey("order_feedback_request.id", ondelete="CASCADE"), nullable=False)
    feedback_response_id: Mapped[UUID | None] = mapped_column(ForeignKey("order_feedback_response.id", ondelete="SET NULL"), nullable=True)
    media_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    storage_url: Mapped[str] = mapped_column(Text, nullable=False)
    upload_status: Mapped[str] = mapped_column(String(64), nullable=False, default="uploaded")
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))


class PrintBatch(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "print_batch"

    batch_type: Mapped[str] = mapped_column(String(80), nullable=False)
    route_code: Mapped[str | None] = mapped_column(ForeignKey("fulfillment_route.route_code"), nullable=True)
    provider_code: Mapped[str | None] = mapped_column(ForeignKey("provider.provider_code"), nullable=True)
    printed_by: Mapped[str] = mapped_column(String(255), nullable=False)
    printed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)
    document_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class PrintBatchItem(Base):
    __tablename__ = "print_batch_item"
    __table_args__ = (Index("ix_print_batch_item_order_operation_id", "order_operation_id"),)

    print_batch_id: Mapped[UUID] = mapped_column(ForeignKey("print_batch.id", ondelete="CASCADE"), primary_key=True)
    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id", ondelete="CASCADE"), primary_key=True)


class WooFulfillmentSync(TimestampMixin, Base):
    """Latest verified Cart milestone awaiting acknowledgement by Woo."""
    __tablename__ = "woo_fulfillment_sync"
    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id"), primary_key=True)
    event_id: Mapped[UUID] = mapped_column(ForeignKey("fulfillment_event.id"), nullable=False)
    target_status: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True, nullable=False)
    lease_token: Mapped[str | None] = mapped_column(String(32), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class ShopifyFulfillmentSync(TimestampMixin, Base):
    """Latest verified Cart milestone awaiting acknowledgement by Shopify."""
    __tablename__ = "shopify_fulfillment_sync"
    order_operation_id: Mapped[UUID] = mapped_column(ForeignKey("order_operation.id"), primary_key=True)
    event_id: Mapped[UUID] = mapped_column(ForeignKey("fulfillment_event.id"), nullable=False)
    target_status: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True, nullable=False)
    lease_token: Mapped[str | None] = mapped_column(String(32), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    payload_json: Mapped[dict] = mapped_column(JSON, nullable=False)
