from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class QueueBucketSummary(BaseModel):
    key: str
    label: str
    count: int
    is_visible: bool
    owner_roles: list[str] = Field(default_factory=list)
    allowed_actions: list[str] = Field(default_factory=list)


class FulfillmentFilterSummary(BaseModel):
    key: str
    label: str
    count: int


class OrderQueueItem(BaseModel):
    id: UUID
    external_order_ref: str
    customer_name: str
    channel_code: str
    route_code: str
    fulfillment_method_code: str | None = None
    fulfillment_group_code: str | None = None
    fulfillment_label: str | None = None
    fulfillment_option_label: str | None = None
    service_level_code: str | None = None
    coverage_code: str | None = None
    delivery_area_code: str | None = None
    delivery_area_label: str | None = None
    state_code: str | None = None
    pickup_location_label: str | None = None
    current_status: str
    payment_state: str
    refund_summary: dict | None = None
    verification_status: str | None = None
    settlement_status: str | None = None
    item_count: int
    order_total_amount: Decimal
    checkout_delivery_charge_amount: Decimal | None
    latest_operational_event_at: datetime
    placed_at: datetime | None = None
    latest_provider_code: str | None
    latest_provider_name: str | None = None
    latest_provider_reference: str | None
    proof_status: str
    print_batch_count: int = 0
    is_actionable: bool
    bucket: str
    blocked_reason: str | None = None
    is_overdue: bool = False
    overdue_reason_code: str | None = None
    overdue_label: str | None = None
    sla_target_at: datetime | None = None


class QueueProviderFilter(BaseModel):
    key: str
    label: str


class OrderQueueResponse(BaseModel):
    buckets: list[QueueBucketSummary]
    active_bucket: str
    fulfillment_filters: list[FulfillmentFilterSummary]
    service_level_filters: list[FulfillmentFilterSummary] = []
    route_filters: list[FulfillmentFilterSummary] = []
    provider_filters: list[QueueProviderFilter] = []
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


class SourceTruthLineResponse(BaseModel):
    sku: str | None = None
    name: str
    quantity: int
    line_total_amount: Decimal


class SourceTruthNoteResponse(BaseModel):
    occurred_at: datetime | None = None
    author: str | None = None
    note: str


class OrderSourceTruthResponse(BaseModel):
    status: str
    source_ref: str | None = None
    source_status: str | None = None
    source_total_amount: Decimal | None = None
    source_delivery_charge_amount: Decimal | None = None
    source_paid_at: datetime | None = None
    source_modified_at: datetime | None = None
    cart_total_amount: Decimal
    cart_line_count: int
    source_line_count: int = 0
    mismatch_reasons: list[str] = Field(default_factory=list)
    lines: list[SourceTruthLineResponse] = Field(default_factory=list)
    notes: list[SourceTruthNoteResponse] = Field(default_factory=list)
    unavailable_reason: str | None = None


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


class ProviderOrderSubmissionResponse(BaseModel):
    id: UUID
    provider_code: str
    provider_location_id: str | None = None
    provider_reference: str | None = None
    submission_status: str
    attempt_count: int
    failure_reason: str | None = None
    submitted_by: str
    submitted_at: datetime
    last_attempted_at: datetime | None = None


class OrderFeedbackRequestSummaryResponse(BaseModel):
    id: UUID
    status: str
    public_url: str
    sent_at: datetime | None = None
    opened_at: datetime | None = None
    submitted_at: datetime | None = None
    expires_at: datetime


class OrderFeedbackResponseSummaryResponse(BaseModel):
    id: UUID
    overall_rating: int
    delivery_rating: int | None = None
    order_quality_rating: int | None = None
    packaging_rating: int | None = None
    item_accuracy_rating: int | None = None
    comments: str | None = None
    issue_category: str | None = None
    needs_followup: bool
    submitted_at: datetime


class OrderFeedbackMediaSummaryResponse(BaseModel):
    id: UUID
    media_kind: str
    file_name: str | None = None
    content_type: str
    byte_size: int
    storage_url: str
    uploaded_at: datetime


class OrderFeedbackSummaryResponse(BaseModel):
    request: OrderFeedbackRequestSummaryResponse | None = None
    response: OrderFeedbackResponseSummaryResponse | None = None
    media: list[OrderFeedbackMediaSummaryResponse] = []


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
    attempt_number: int = 1
    id: UUID
    external_order_ref: str
    storefront_code: str
    channel_code: str
    route_code: str
    route_name: str | None = None
    fulfillment_method_code: str | None = None
    service_level_code: str | None = None
    coverage_code: str | None = None
    delivery_area_code: str | None = None
    delivery_area_label: str | None = None
    state_code: str | None = None
    pickup_location_code: str | None = None
    pickup_location_label: str | None = None
    pickup_readiness_policy: str | None = None
    pickup_availability_state: str | None = None
    pickup_available: bool = False
    fulfillment_label: str | None = None
    fulfillment_option_label: str | None = None
    destination_label: str | None = None
    delivery_address_label: str | None = None
    delivery_address_line_1: str | None = None
    delivery_address_line_2: str | None = None
    delivery_city: str | None = None
    delivery_state: str | None = None
    delivery_postcode: str | None = None
    delivery_country: str | None = None
    same_day_policy_version_used: UUID | None = None
    current_status: str
    print_block_reason: str | None = None
    payment_state: str
    refund_summary: dict | None = None
    fulfilment_status: str | None = None
    fulfilment_on_hold: bool = False
    resolution_history: list[dict] = []
    customer_name_snapshot: str
    customer_ref: str | None = None
    currency_code: str
    order_total_amount: Decimal
    checkout_delivery_charge_amount: Decimal | None
    reconciliation_block_reasons: list[str] = []
    source_charge_breakdown: dict[str, str] | None = None
    approved_zero_value_exception: bool = False
    zero_value_exception_reason_code: str | None = None
    zero_value_exception_note: str | None = None
    zero_value_exception_approved_by: str | None = None
    zero_value_exception_approved_at: datetime | None = None
    odoo_sale_order_ref: str | None
    odoo_delivery_ref: str | None
    placed_at: datetime | None = None
    created_at: datetime | None = None
    is_actionable: bool
    lines: list[OrderLineResponse]
    assignments: list[AssignmentResponse]
    resolutions: list[ResolutionCaseResponse]
    payment_snapshots: list[PaymentSnapshotResponse]
    provider_order_submissions: list[ProviderOrderSubmissionResponse] = []
    notification_handoffs: list[dict] = []
    can_receive_return: bool = False
    woo_fulfillment_sync: dict | None = None
    shopify_fulfillment_sync: dict | None = None
    print_batch_ids: list[UUID]
    feedback: OrderFeedbackSummaryResponse | None = None


class CustomerCommAttemptResponse(BaseModel):
    attempt_number: int
    status: str
    started_at: datetime
    completed_at: datetime | None = None
    provider_code: str | None = None
    failure_reason: str | None = None


class CustomerCommItemResponse(BaseModel):
    notification_id: UUID
    event_type: str
    event_label: str
    status: str
    subject: str | None = None
    recipient_email: str | None = None
    attempt_count: int
    max_attempts: int
    created_at: datetime
    last_attempted_at: datetime | None = None
    next_attempt_at: datetime | None = None
    failure_reason: str | None = None
    can_retry: bool = False
    delivery_status: str | None = None
    delivery_status_label: str | None = None
    delivery_reason: str | None = None
    delivery_at: datetime | None = None
    attempts: list[CustomerCommAttemptResponse] = []


class CustomerCommsSummaryResponse(BaseModel):
    total_notifications: int
    sent: int
    pending: int
    processing: int
    failed: int
    suppressed: int
    retryable: int
    delivered: int = 0
    delayed: int = 0
    bounced: int = 0
    sending_paused: bool = False
    latest_status: str | None = None
    latest_status_label: str | None = None
    latest_event_type: str | None = None
    latest_event_label: str | None = None
    latest_at: datetime | None = None
    latest_failure_reason: str | None = None


class CustomerCommsResponse(BaseModel):
    status: str
    source_ref: str | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    unavailable_reason: str | None = None
    summary: CustomerCommsSummaryResponse
    items: list[CustomerCommItemResponse]


class OrderCustomerCommsSummaryResponse(CustomerCommsSummaryResponse):
    pass


class OrderCustomerCommsResponse(CustomerCommsResponse):
    summary: OrderCustomerCommsSummaryResponse


class CustomerCommRetryResponse(BaseModel):
    status: str
    notification_id: UUID
    queued_at: datetime | None = None


class OrderSourceReconciliationRetryResponse(BaseModel):
    status: str
    order_operation_id: UUID
    source_ref: str | None = None
    current_status: str
    is_actionable: bool
    block_reasons: list[str] = []
    message: str | None = None


class ZeroValueExceptionApprovalRequest(BaseModel):
    reason_code: str
    note: str


class ZeroValueExceptionApprovalResponse(BaseModel):
    status: str
    order_operation_id: UUID
    current_status: str
    is_actionable: bool
    approved_zero_value_exception: bool
    reason_code: str
    note: str
    approved_by: str
    approved_at: datetime
    remaining_block_reasons: list[str] = []


class WooCartTitanParitySummary(BaseModel):
    scanned: int
    valid: int
    held: int
    invalid: int
    missing: int
    status_drift: int = 0


class WooCartTitanParityFinding(BaseModel):
    source_ref: str | None = None
    external_order_ref: str | None = None
    cart_titan_operation_id: UUID | None = None
    classification: str
    reason: str
    source_status: str | None = None
    expected_status: str | None = None
    current_status: str | None = None
    reconciliation_block_reasons: list[str] = []
    last_relay_job_state: dict | None = None
    replay_result: dict | None = None


class WooCartTitanParityResponse(BaseModel):
    status: str
    generated_at: datetime
    lookback_started_at: datetime | None = None
    source_system: str
    summary: WooCartTitanParitySummary
    findings: list[WooCartTitanParityFinding]
    auto_replay_missing: bool = False
    auto_replay_status_drift: bool = True
    unavailable_reason: str | None = None


class PrintBatchRequest(BaseModel):
    order_operation_ids: list[UUID]
    note: str | None = None


class PackingSlipPdfRequest(BaseModel):
    order_operation_ids: list[UUID]
    note: str | None = None
    record_print_batch: bool = False
    packing_slip_format: Literal["letter", "a4", "thermal_4x6", "thermal_roll"] = "letter"


class StatusNoteRequest(BaseModel):
    expected_attempt: int | None = Field(default=None, ge=1)
    note: str | None = None


class PickupCompletionRequest(BaseModel):
    expected_attempt: int | None = Field(default=None, ge=1)
    note: str | None = None


class PickupDeliveryRequest(BaseModel):
    expected_attempt: int | None = Field(default=None, ge=1)
    address: str = Field(min_length=3, max_length=255)
    fee: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    customer_confirmed: bool


class FezLockerSubmissionResponse(BaseModel):
    status: str
    submission_id: UUID | None = None
    order_operation_id: UUID
    provider_code: str
    provider_reference: str | None = None
    provider_location_id: str | None = None
    failure_reason: str | None = None


class FezBookingReconcileRequest(BaseModel):
    provider_reference: str
    note: str


class FezStatusIngestResponse(FezLockerSubmissionResponse):
    pass


class ExternalOrderProviderSubmissionStatusResponse(BaseModel):
    external_order_ref: str
    order_operation_id: UUID
    current_status: str
    route_code: str
    fulfillment_method_code: str | None = None
    booking_block_reasons: list[str] = []
    payment_state: str | None = None
    is_actionable: bool | None = None
    latest_provider_status_code: str | None = None
    provider_order_submissions: list[ProviderOrderSubmissionResponse] = []


class OrderFeedbackCreateRequest(BaseModel):
    trigger_event_type: str = "manual"


class OrderFeedbackCreateResponse(BaseModel):
    feedback_request_id: UUID
    order_operation_id: UUID
    status: str
    public_url: str
    token: str
    expires_at: datetime


class PublicOrderFeedbackLineResponse(BaseModel):
    product_name_snapshot: str
    variant_name_snapshot: str | None = None
    quantity_ordered: int


class PublicOrderFeedbackContextResponse(BaseModel):
    feedback_request_id: UUID
    order_reference: str
    customer_display_name: str
    storefront_code: str
    channel_code: str
    route_code: str
    status: str
    expires_at: datetime
    submitted_at: datetime | None = None
    lines: list[PublicOrderFeedbackLineResponse]


class PublicOrderFeedbackMediaUploadResponse(BaseModel):
    ok: bool
    media: OrderFeedbackMediaSummaryResponse


class PublicOrderFeedbackSubmitRequest(BaseModel):
    overall_rating: int
    delivery_rating: int | None = None
    order_quality_rating: int | None = None
    packaging_rating: int | None = None
    item_accuracy_rating: int | None = None
    issue_category: str | None = None
    comments: str | None = None


class PublicOrderFeedbackSubmitResponse(BaseModel):
    ok: bool
    feedback_response_id: UUID
    status: str
    submitted_at: datetime


class QualityCheckRequest(BaseModel):
    expected_attempt: int | None = Field(default=None, ge=1)
    qc_reason_code: str | None = None
    qc_note: str | None = None


class StatusOverrideRequest(BaseModel):
    expected_attempt: int | None = Field(default=None, ge=1)
    target_status: str
    note: str | None = None


class ProviderAssignmentRequest(BaseModel):
    expected_attempt: int | None = Field(default=None, ge=1)
    provider_code: str
    provider_mode: str | None = None
    estimated_delivery_cost_amount: Decimal | None = None
    note: str | None = None


class ReturnReceiptRequest(BaseModel):
    expected_attempt: int | None = Field(default=None, ge=1)
    physically_received: Literal[True]
    condition: Literal["intact", "damaged", "items_missing"]
    reason: str = Field(min_length=1, max_length=1000)


class WaybillRequest(BaseModel):
    assignment_id: UUID
    reference: str = Field(min_length=1, max_length=255)
    expected_reference: str | None = Field(default=None, max_length=255)
    note: str | None = Field(default=None, max_length=1000)


class HandoverRequest(BaseModel):
    expected_attempt: int | None = Field(default=None, ge=1)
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
    resolution_type: Literal["cancellation", "refund", "exchange", "replacement", "redelivery"]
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


class DeliveryMappingOptionResponse(BaseModel):
    delivery_area_code: str
    delivery_area_label: str
    state_code: str
    coverage_code: str
    coverage_label: str


class DeliveryMappingOptionsResponse(BaseModel):
    order_operation_id: UUID
    current_delivery_area_code: str | None = None
    current_state_code: str | None = None
    current_coverage_code: str | None = None
    items: list[DeliveryMappingOptionResponse]


class DeliveryMappingUpdateRequest(BaseModel):
    delivery_area_code: str
    coverage_code: str
    note: str | None = None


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
    matches_order: bool = True


class DeliveryAssignmentOptionsResponse(BaseModel):
    order_operation_id: UUID
    route_code: str
    required_fulfillment_method_code: str | None = None
    required_service_code: str | None = None
    required_coverage_code: str | None = None
    items: list[DeliveryAssignmentOptionResponse]


class ProviderWorkspaceOrderResponse(BaseModel):
    id: UUID
    external_order_ref: str
    customer_name: str
    destination_label: str
    current_status: str
    latest_provider_code: str | None
    provider_assignment_id: UUID
    attempt_number: int = 1
    provider_instruction: str | None = None
    actual_delivery_cost_amount: Decimal | None = None


class ProviderWorkspaceOrdersResponse(BaseModel):
    items: list[ProviderWorkspaceOrderResponse]


class ProviderWorkspaceStatusUpdateRequest(BaseModel):
    expected_assignment_id: UUID | None = None
    provider_status_code: str
    delivery_fee_amount: Decimal | None = None
    note: str | None = None


class PickupWorkspaceLookupResponse(BaseModel):
    attempt_number: int = 1
    id: UUID
    external_order_ref: str
    customer_name: str
    pickup_location_code: str | None = None
    pickup_location_label: str
    pickup_readiness_policy: str | None = None
    pickup_availability_state: str | None = None
    item_count: int
    current_status: str
    pickup_completed_at: datetime | None = None
    pickup_completed_by: str | None = None
    pickup_completion_note: str | None = None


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
