export type AuthUser = {
  id: string;
  email: string;
  name: string;
  provider_code?: string | null;
  role_codes: string[];
  permissions: string[];
  settlement_workspace_retired?: boolean;
  settlement_odoo_url?: string | null;
};

export type SettlementReviewStatus = "ready_for_odoo" | "in_review" | "action_needed" | "posted";

export type SettlementReviewBatch = {
  id?: string;
  provider_code: string;
  settlement_reference: string;
  settlement_date?: string | null;
  currency?: string | null;
  gross_amount: string | number;
  fee_amount: string | number;
  adjustment_amount?: string | number | null;
  net_amount: string | number;
  matched_count: number;
  open_exception_count: number;
  transaction_count: number;
  status: SettlementReviewStatus | string;
  odoo_move_name?: string | null;
  posted_at?: string | null;
  closed_at?: string | null;
  closed_by?: string | null;
};

export type SettlementReviewException = {
  id: string;
  exception_code?: string | null;
  severity?: string | null;
  status: string;
  summary: string;
  required_action?: string | null;
  raw_context?: Record<string, unknown>;
  created_at?: string | null;
  resolved_at?: string | null;
  resolved_by?: string | null;
  resolution_action?: string | null;
  resolution_note?: string | null;
};

export type SettlementReviewTransaction = {
  id: string;
  provider_code?: string | null;
  settlement_reference?: string | null;
  transaction_reference: string;
  alternate_references?: string[];
  settlement_status?: string | null;
  currency?: string | null;
  gross_amount: string | number;
  fee_amount?: string | number | null;
  net_amount?: string | number | null;
  settled_at?: string | null;
  match?: {
    match_status?: string | null;
    match_tier?: string | null;
    match_reference_tier?: string | null;
    auto_accepted?: boolean;
    match_reason?: string | null;
    amount_delta?: string | number | null;
    blocking_reasons?: string[];
  } | null;
  exceptions?: SettlementReviewException[];
  status: "matched" | "exception" | "review" | string;
};

export type SettlementReviewListResponse = {
  items: SettlementReviewBatch[];
  total: number;
  limit: number;
  offset: number;
  summary?: Record<string, number>;
};

export type SettlementReviewDetail = SettlementReviewBatch & {
  transactions: SettlementReviewTransaction[];
};

export type BucketSummary = {
  key: string;
  label: string;
  count: number;
  is_visible?: boolean;
  owner_roles?: string[];
  allowed_actions?: string[];
};

export type FulfillmentFilter = {
  key: string;
  label: string;
  count: number;
};

export type ServiceLevelFilter = {
  key: string;
  label: string;
  count?: number;
};

export type OrderQueueItem = {
  id: string;
  external_order_ref: string;
  customer_name: string;
  channel_code: string;
  route_code: string;
  fulfillment_method_code?: string | null;
  fulfillment_group_code?: string | null;
  fulfillment_label?: string | null;
  fulfillment_option_label?: string | null;
  service_level_code?: string | null;
  coverage_code?: string | null;
  delivery_area_code?: string | null;
  delivery_area_label?: string | null;
  state_code?: string | null;
  pickup_location_label?: string | null;
  current_status: string;
  payment_state: string;
  refund_summary?: RefundSummary | null;
  verification_status?: string | null;
  settlement_status?: string | null;
  item_count: number;
  order_total_amount: string | number;
  checkout_delivery_charge_amount?: string | number | null;
  latest_operational_event_at: string;
  placed_at?: string | null;
  latest_provider_code?: string | null;
  latest_provider_name?: string | null;
  latest_provider_reference?: string | null;
  proof_status: string;
  is_actionable: boolean;
  bucket: string;
  blocked_reason?: string | null;
  print_batch_count?: number;
  is_overdue?: boolean;
  overdue_label?: string | null;
};

export type QueueResponse = {
  buckets: BucketSummary[];
  active_bucket: string;
  fulfillment_filters: FulfillmentFilter[];
  service_level_filters?: ServiceLevelFilter[];
  route_filters?: ServiceLevelFilter[];
  provider_filters?: { key: string; label: string }[];
  items: OrderQueueItem[];
  total: number;
  limit: number;
  offset: number;
};

export type TimelineEntry = {
  source: string;
  event_type: string;
  occurred_at: string;
  actor?: string | null;
  from_status?: string | null;
  to_status?: string | null;
  note?: string | null;
};

export type OrderLine = {
  id: string;
  sku: string;
  product_name_snapshot: string;
  variant_name_snapshot?: string | null;
  quantity_ordered: number;
  line_total_amount: string | number;
};

export type Assignment = {
  id: string;
  provider_code: string;
  provider_name?: string | null;
  provider_mode: string;
  assignment_status: string;
  provider_reference?: string | null;
  estimated_delivery_cost_amount?: string | number | null;
  actual_delivery_cost_amount?: string | number | null;
  assigned_at: string;
  note?: string | null;
};

export type PaymentSnapshot = {
  id: string;
  payment_provider_code: string;
  payment_method_code?: string | null;
  provider_transaction_ref?: string | null;
  amount_captured?: string | number | null;
  currency_code: string;
  payment_status: string;
  verification_status: string;
  settlement_status?: string | null;
  verified_at?: string | null;
};

export type ResolutionCase = {
  id: string;
  resolution_type: string;
  current_status: string;
  request_channel: string;
  request_source: string;
  request_reason_code?: string | null;
  request_reason_note?: string | null;
  financial_effect_mode?: string | null;
  created_at: string;
};

export type RefundSummary = {
  status: string; label: string; currency: string;
  confirmed_amount: string; pending_amount: string;
  source_reported: boolean; requires_review: boolean;
  additional_payment?: {status:string;label:string;confirmed_amount:string;pending_amount:string;currency:string;confirmation_sources:string[]};
};

export type ResolutionHistory = {
  id: string; type: string; status: string; problem?: string | null;
  reported_by?: string | null; created_at: string; outcome?: string | null;
  customer_decision?: string | null; customer_confirmed: boolean;
  contact_channel?: string | null; decision_by?: string | null; decision_at?: string | null;
  refund_due?: string | null; approved_by?: string | null; approved_at?: string | null;
  resume_status?: string | null; refund_confirmed_amount?: string | null; additional_payment_due?: string | null; additional_payment_confirmed_amount?: string | null; local_test_adapter?: boolean;
  items: Array<{sku: string; name: string; quantity: number; outcome: string; original_amount?: string | null;
    replacement_sku?: string | null; replacement_name?: string | null; replacement_amount?: string | null}>;
  actions: Array<{id: string; type: string; status: string}>;
  events: Array<{type: string; note?: string | null; actor?: string | null; at: string}>;
};

export type OrderDetail = {
  attempt_number?: number;
  can_receive_return?: boolean;
  woo_fulfillment_sync?: {target_status:string;status:string;attempt_count:number;last_error:string|null;acknowledged_at:string|null}|null;
  shopify_fulfillment_sync?: {target_status:string;status:string;attempt_count:number;last_error:string|null;acknowledged_at:string|null}|null;
  id: string;
  external_order_ref: string;
  storefront_code: string;
  channel_code: string;
  route_code: string;
  route_name?: string | null;
  fulfillment_method_code?: string | null;
  service_level_code?: string | null;
  coverage_code?: string | null;
  delivery_area_code?: string | null;
  delivery_area_label?: string | null;
  state_code?: string | null;
  pickup_location_label?: string | null;
  pickup_readiness_policy?: string | null;
  pickup_availability_state?: string | null;
  pickup_available?: boolean;
  fulfillment_label?: string | null;
  fulfillment_option_label?: string | null;
  destination_label?: string | null;
  delivery_address_label?: string | null;
  delivery_address_line_1?: string | null;
  delivery_address_line_2?: string | null;
  delivery_city?: string | null;
  delivery_state?: string | null;
  delivery_postcode?: string | null;
  delivery_country?: string | null;
  current_status: string;
  print_block_reason?: string | null;
  payment_state: string;
  refund_summary?: RefundSummary | null;
  fulfilment_status?: string | null;
  fulfilment_on_hold?: boolean;
  resolution_history?: ResolutionHistory[];
  customer_name_snapshot: string;
  customer_ref?: string | null;
  currency_code: string;
  order_total_amount: string | number;
  checkout_delivery_charge_amount?: string | number | null;
  reconciliation_block_reasons: string[];
  source_charge_breakdown?: { shipping: string; fees: string; tax: string } | null;
  approved_zero_value_exception: boolean;
  odoo_sale_order_ref?: string | null;
  odoo_delivery_ref?: string | null;
  placed_at?: string | null;
  created_at?: string | null;
  is_actionable: boolean;
  lines: OrderLine[];
  assignments: Assignment[];
  resolutions: ResolutionCase[];
  payment_snapshots: PaymentSnapshot[];
  provider_order_submissions?: Array<{ provider_code: string; submission_status: string; provider_reference?: string | null; failure_reason?: string | null }>;
  notification_handoffs?: Array<{ id: string; event_type: string; status: string; attempt_count: number; last_error?: string | null }>;
  print_batch_ids: string[];
  feedback?: {
    request?: { status?: string; public_url?: string | null; created_at?: string | null } | null;
    response?: { rating?: number | null; comments?: string | null; submitted_at?: string | null } | null;
    media?: Array<{ id?: string; url?: string; label?: string; file_name?: string }>;
  };
};

export type CustomerComms = {
  status: string;
  source_ref?: string | null;
  customer_name?: string | null;
  customer_email?: string | null;
  unavailable_reason?: string | null;
  summary: {
    total_notifications: number;
    sent: number;
    pending: number;
    processing: number;
    failed: number;
    suppressed: number;
    retryable: number;
    delivered?: number;
    delayed?: number;
    bounced?: number;
    sending_paused?: boolean;
    latest_status?: string | null;
    latest_event_label?: string | null;
    latest_at?: string | null;
    latest_failure_reason?: string | null;
  };
  items: Array<{
    notification_id: string;
    event_type: string;
    event_label: string;
    status: string;
    subject?: string | null;
    recipient_email?: string | null;
    attempt_count: number;
    max_attempts: number;
    created_at: string;
    last_attempted_at?: string | null;
    next_attempt_at?: string | null;
    failure_reason?: string | null;
    can_retry: boolean;
    delivery_status?: string | null;
    delivery_status_label?: string | null;
    delivery_reason?: string | null;
    delivery_at?: string | null;
  }>;
};

export type OrderSourceTruth = {
  status: string;
  source_ref?: string | null;
  source_status?: string | null;
  source_total_amount?: string | number | null;
  source_delivery_charge_amount?: string | number | null;
  source_paid_at?: string | null;
  source_modified_at?: string | null;
  cart_total_amount: string | number;
  cart_line_count: number;
  source_line_count: number;
  mismatch_reasons: string[];
  lines: Array<{ sku?: string | null; name: string; quantity: number; line_total_amount: string | number }>;
  notes: Array<{ occurred_at?: string | null; author?: string | null; note: string }>;
  unavailable_reason?: string | null;
};

export type ProductivityKpi = {
  id?: string | null;
  team_code: string;
  team_label: string;
  metric_code: string;
  metric_label: string;
  calculation?: string | null;
  target_label?: string | null;
  weight_percent?: string | number | null;
  measurement_mode?: string | null;
  target_value: string | number;
  period_code: string;
  is_active: boolean;
  updated_by?: string | null;
  notes?: string | null;
};

export type ProductivitySummary = {
  start_date: string;
  end_date: string;
  day_count: number;
  teams: Array<{
    team_code: string;
    team_label: string;
    total_actions: number;
    metrics: Array<{
      metric_code: string;
      metric_label: string;
      actual_value: number;
      target_value: string | number;
      period_code: string;
      target_for_range: string | number;
      attainment_percent?: string | number | null;
    }>;
    actors: Array<{
      actor_ref: string;
      total_actions: number;
      metrics: Array<{ metric_code: string; metric_label: string; actual_value: number }>;
    }>;
  }>;
};

export type OverviewResponse = {
  ready_to_pack: number;
  picked: number;
  ready: number;
  in_progress: number;
  needs_attention: number;
  overdue_summary?: {
    scope?: string;
    total?: number;
    items?: Array<{ label?: string; count?: number; reason_code?: string }>;
  };
  route_breakdown?: {
    total?: number;
    items?: Array<{ key?: string; label?: string; count?: number }>;
  };
};

export type ListResponse<T = Record<string, unknown>> = {
  items: T[];
  total?: number;
  limit?: number;
  offset?: number;
  [key: string]: unknown;
};
