from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class QueueBucketSummary(BaseModel):
    key: str
    label: str
    count: int
    is_visible: bool


class OrderQueueItem(BaseModel):
    id: UUID
    external_order_ref: str
    customer_name: str
    channel_code: str
    route_code: str
    service_level_code: str | None = None
    current_status: str
    payment_state: str
    verification_status: str | None = None
    settlement_status: str | None = None
    item_count: int
    order_total_amount: Decimal
    checkout_delivery_charge_amount: Decimal | None
    latest_operational_event_at: datetime
    latest_provider_code: str | None
    latest_provider_reference: str | None
    proof_status: str
    is_actionable: bool
    bucket: str
    blocked_reason: str | None = None


class OrderQueueResponse(BaseModel):
    buckets: list[QueueBucketSummary]
    active_bucket: str
    items: list[OrderQueueItem]
    total: int
    limit: int
    offset: int


class TimelineEntry(BaseModel):
    source: str
    event_type: str
    occurred_at: datetime
    actor: str | None = None
    from_status: str | None = None
    to_status: str | None = None
    note: str | None = None


class OrderLineResponse(BaseModel):
    id: UUID
    sku: str
    product_name_snapshot: str
    variant_name_snapshot: str | None
    quantity_ordered: int
    line_total_amount: Decimal


class AssignmentResponse(BaseModel):
    id: UUID
    provider_code: str
    provider_name: str | None = None
    provider_mode: str
    assignment_status: str
    provider_reference: str | None
    estimated_delivery_cost_amount: Decimal | None
    actual_delivery_cost_amount: Decimal | None
    assigned_at: datetime
    note: str | None


class ResolutionCaseResponse(BaseModel):
    id: UUID
    resolution_type: str
    current_status: str
    request_channel: str
    request_source: str
    request_reason_code: str | None
    request_reason_note: str | None
    financial_effect_mode: str | None
    created_at: datetime


class PaymentSnapshotResponse(BaseModel):
    id: UUID
    payment_provider_code: str
    payment_method_code: str | None
    provider_transaction_ref: str | None
    amount_captured: Decimal | None
    currency_code: str
    payment_status: str
    verification_status: str
    settlement_status: str | None = None
    verified_at: datetime | None


class PaymentSnapshotCreateRequest(BaseModel):
    payment_provider_code: str
    payment_method_code: str | None = None
    provider_transaction_ref: str | None = None
    provider_payment_id: str | None = None
    channel_transaction_ref: str | None = None
    merchant_reference: str | None = None
    amount_authorized: Decimal | None = None
    amount_captured: Decimal | None = None
    currency_code: str = "NGN"
    payment_status: str
    verification_status: str
    verification_source: str | None = None
    raw_reference_snapshot_json: dict | None = None


class OrderDetailResponse(BaseModel):
    id: UUID
    external_order_ref: str
    storefront_code: str
    channel_code: str
    route_code: str
    service_level_code: str | None = None
    current_status: str
    payment_state: str
    customer_name_snapshot: str
    customer_ref: str | None = None
    currency_code: str
    order_total_amount: Decimal
    checkout_delivery_charge_amount: Decimal | None
    odoo_sale_order_ref: str | None
    odoo_delivery_ref: str | None
    placed_at: datetime | None = None
    created_at: datetime | None = None
    lines: list[OrderLineResponse]
    assignments: list[AssignmentResponse]
    resolutions: list[ResolutionCaseResponse]
    payment_snapshots: list[PaymentSnapshotResponse]
    print_batch_ids: list[UUID]


class PrintBatchRequest(BaseModel):
    order_operation_ids: list[UUID]
    note: str | None = None


class PackingSlipPdfRequest(BaseModel):
    order_operation_ids: list[UUID]
    note: str | None = None
    record_print_batch: bool = False


class StatusNoteRequest(BaseModel):
    note: str | None = None


class QualityCheckRequest(BaseModel):
    qc_reason_code: str | None = None
    qc_note: str | None = None


class StatusOverrideRequest(BaseModel):
    target_status: str
    note: str | None = None


class ProviderAssignmentRequest(BaseModel):
    provider_code: str
    provider_mode: str
    estimated_delivery_cost_amount: Decimal | None = None
    note: str | None = None


class HandoverRequest(BaseModel):
    handover_mode: str
    handover_party_type: str
    handover_party_ref: str | None = None
    note: str | None = None


class ProviderStatusUpdateRequest(BaseModel):
    provider_code: str
    provider_assignment_id: UUID
    update_source_type: str
    provider_status_code: str
    mapped_internal_status: str
    submitted_by_ref: str | None = None
    submitted_by_display: str | None = None
    status_note: str | None = None
    actual_delivery_cost_amount: Decimal | None = None


class DeliveryCostRequest(BaseModel):
    provider_assignment_id: UUID
    actual_delivery_cost_amount: Decimal
    note: str | None = None


class ResolutionCaseCreateRequest(BaseModel):
    resolution_type: str
    request_source: str
    request_channel: str
    request_reason_code: str | None = None
    request_reason_note: str | None = None
    financial_effect_mode: str | None = None


class ResolutionApprovalRequest(BaseModel):
    note: str | None = None
    customer_visible_outcome: str | None = None


class ResolutionEffectRequest(BaseModel):
    effect_type: str
    effect_status: str
    target_system: str
    target_reference: str | None = None
    failure_reason: str | None = None
    note: str | None = None


class WorkflowMutationResponse(BaseModel):
    status: str
    order_operation_id: UUID


class DeliveryAssignmentOptionResponse(BaseModel):
    provider_code: str
    provider_name: str
    provider_mode: str
    fulfillment_method_codes: list[str]
    service_codes: list[str]
    coverage_codes: list[str]
    default_cost_policy: str | None = None
    supports_api: bool
    requires_manual_update: bool
    integration_enabled: bool


class DeliveryAssignmentOptionsResponse(BaseModel):
    order_operation_id: UUID
    route_code: str
    required_fulfillment_method_code: str | None = None
    items: list[DeliveryAssignmentOptionResponse]


class YmirOrderLinePayload(BaseModel):
    sku: str
    quantity: Decimal
    unit_price: Decimal | None = None
    name: str | None = None


class YmirOrderCustomerPayload(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None


class YmirNormalizedOrderPayload(BaseModel):
    channel_code: str
    external_id: str
    canonical_ref: str | None = None
    occurred_at: datetime | None = None
    source_system: str = "ymir"
    payload: dict
