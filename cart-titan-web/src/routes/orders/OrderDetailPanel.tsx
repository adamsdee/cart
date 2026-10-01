import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  ArrowLeft,
  Copy,
  CreditCard,
  FileText,
  History,
  Mail,
  MapPin,
  MessageSquare,
  MoreHorizontal,
  Package,
  Printer,
  Route,
  ShieldCheck,
  Truck,
  Wrench,
  X,
} from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, postJson } from "../../shared/api/client";
import type { Assignment, CustomerComms, OrderDetail, OrderSourceTruth, TimelineEntry } from "../../shared/api/types";
import { dateTime, money, titleCase } from "../../shared/formatting/format";
import { ErrorState, LoadingState } from "../../shared/ui/StateViews";
import { canFinanceLane, hasPermission } from "../../app/access";
import { useAuth } from "../../shared/auth/AuthContext";
import { getPrintBlockReason, getPrintReadiness, openPackingSlipPdf } from "../../shared/orders/packingSlips";
import { CloseableDetails } from "../../shared/ui/CloseableDetails";

type Props = {
  orderId: string;
  routeKind: "orders" | "logistics" | "finance";
  onClose: () => void;
  variant?: "drawer" | "page";
};

type AssignmentOption = {
  provider_code: string;
  provider_name: string;
  provider_mode: string;
  service_codes?: string[];
  coverage_codes?: string[];
  supports_api?: boolean;
  requires_manual_update?: boolean;
  integration_enabled?: boolean;
};

type AssignmentOptionsResponse = {
  items: AssignmentOption[];
  required_service_code?: string | null;
  required_coverage_code?: string | null;
  required_fulfillment_method_code?: string | null;
};

type MappingOption = {
  delivery_area_code: string;
  delivery_area_label?: string | null;
  state_code?: string | null;
  coverage_code: string;
  coverage_label?: string | null;
};

type MappingOptionsResponse = {
  items: MappingOption[];
};

type ReplayResult = {
  status?: string;
  reason?: string;
  event_type?: string;
};

type DetailIconTone = "green" | "blue" | "purple" | "amber" | "orange";

const DetailIcon = ({ icon: Icon, tone }: { icon: typeof Activity; tone: DetailIconTone }) => (
  <span className={`order-detail-icon order-detail-icon-${tone}`} aria-hidden="true">
    <Icon size={15} strokeWidth={1.8} />
  </span>
);

const workflowStatusDescriptions: Record<string, string> = {
  needs_printing: "Slip not printed yet.",
  ready_to_pack: "Printed and waiting on the packing floor.",
  picked: "Packed by picker and waiting for QC.",
  ready: "QC-approved and ready for dispatch.",
  delivered: "Delivery was completed.",
  pickup_completed: "Customer pickup was completed.",
  cancelled_complete: "Source order was cancelled or failed and is no longer actionable.",
  refunded_complete: "Refund is complete and the order is no longer actionable.",
  returned_complete: "Return is complete and the order is no longer actionable.",
  closed: "Closed after a resolution or legacy terminal event.",
};

const statusLabels: Record<string, string> = {
  cancelled_complete: "Cancelled",
  refunded_complete: "Refunded",
  returned_complete: "Returned",
  pickup_completed: "Pickup completed",
};

const statusLabel = (status: string) => statusLabels[status] || titleCase(status);

const timelineEventLabels: Record<string, string> = {
  slip_printed: "Slip printed",
  order_picked: "Marked picked",
  qc_passed: "QC passed",
  qc_failed: "Returned for rework",
  delivery_dispatch_notification_requested: "Dispatch update requested",
  pickup_ready_email_requested: "Pickup email requested",
  pickup_collected: "Pickup collected",
  pickup_completed: "Pickup completed",
  order_feedback_notification_requested: "Order feedback requested",
  packing_overdue: "Packing overdue",
  pickup_ready_overdue: "Pickup ready overdue",
  customer_collection_overdue: "Customer collection overdue",
  dispatch_overdue: "Dispatch overdue",
  delivery_completion_overdue: "Delivery completion overdue",
  status_overridden: "Status override",
  sent_to_finance_review: "Sent to finance review",
  finance_note_added: "Finance note added",
  source_reconciliation_required: "Source reconciliation required",
  source_reconciliation_attempted: "Source reconciliation attempted",
  source_reconciliation_failed: "Source reconciliation failed",
  source_reconciliation_resolved: "Source reconciliation resolved",
};

const sourceReconciliationReasonLabels: Record<string, string> = {
  missing_line_items: "No order line items were received from Woo.",
  missing_positive_quantity_line_items: "No item on the order has a quantity greater than zero.",
  missing_positive_line_total: "No item on the order has a positive line total.",
  zero_order_total: "The order total received from Woo is zero.",
  source_line_count_mismatch: "Cart line count differs from Woo.",
  source_total_mismatch: "Cart total differs from Woo.",
  cart_missing_product_lines: "Cart has no valid product lines for this Woo order.",
};

const timelineNote = (event: TimelineEntry, options: { sourceReconciliationResolved?: boolean } = {}) => {
  if (event.event_type !== "source_reconciliation_required" || !event.note) return event.note || "";
  const parts = event.note.split(",").map((part) => part.trim()).filter(Boolean);
  const note =
    !parts.length || parts.some((part) => !(part in sourceReconciliationReasonLabels))
      ? event.note
      : parts.map((part) => sourceReconciliationReasonLabels[part]).join("; ");
  return options.sourceReconciliationResolved
    ? `Resolved automatically. Current Cart lines and totals are valid. Original issue: ${note}`
    : note;
};

const financePaymentStatusOptions = [
  { value: "success", label: "Success" },
  { value: "paid", label: "Paid" },
  { value: "manual_review", label: "Manual review" },
  { value: "failed", label: "Failed" },
];

const financeSettlementStatusOptions = [
  { value: "", label: "Not captured yet" },
  { value: "settled", label: "Settled" },
  { value: "pending_settlement", label: "Pending settlement" },
  { value: "settlement_exception", label: "Settlement exception" },
];

const financePaymentMethodOptions = [
  { value: "card", label: "Card" },
  { value: "transfer", label: "Transfer" },
  { value: "ussd", label: "USSD" },
  { value: "bank", label: "Bank" },
];

const financeCurrencyOptions = ["NGN", "USD", "GBP"];

const commsFallback = (detail?: OrderDetail): CustomerComms => ({
  status: "unavailable",
  customer_name: detail?.customer_name_snapshot,
  summary: {
    total_notifications: 0,
    sent: 0,
    pending: 0,
    processing: 0,
    failed: 0,
    suppressed: 0,
    retryable: 0,
  },
  items: [],
  unavailable_reason: "Customer comms are temporarily unavailable from Ymir.",
});

const fulfillmentGroup = (value?: string | null) => {
  const normalized = String(value || "").toLowerCase();
  if (normalized.includes("pickup")) return "pickup";
  if (normalized.includes("delivery") || normalized.includes("shipping")) return "delivery";
  return normalized || "delivery";
};

const isStorePickup = (detail: OrderDetail) => detail.fulfillment_method_code === "store_pickup" || fulfillmentGroup(detail.fulfillment_method_code) === "pickup";

const needsDeliveryMapping = (detail?: OrderDetail) =>
  Boolean(detail) && fulfillmentGroup(detail?.fulfillment_method_code) === "delivery" && (!detail?.delivery_area_code || !detail?.state_code || !detail?.coverage_code);

const providerModeLabel = (provider?: AssignmentOption | Assignment | null) => {
  if (!provider) return "Not set";
  if ("supports_api" in provider && provider.supports_api && provider.integration_enabled) return "API-connected";
  if (provider.provider_mode === "provider_form") return "Provider form";
  if (provider.provider_mode === "sheet_update") return "Sheet-assisted";
  if (provider.provider_mode === "manual_update") return "Manual follow-up";
  return titleCase(provider.provider_mode);
};

const fulfillmentLabel = (detail: OrderDetail) => detail.fulfillment_option_label || detail.fulfillment_label || detail.route_name || titleCase(detail.route_code);
const fulfillmentOptionLabel = (detail: OrderDetail) => detail.fulfillment_option_label || detail.fulfillment_label || (detail.fulfillment_method_code ? titleCase(detail.fulfillment_method_code) : titleCase(detail.route_code));
const fulfillmentDestinationLabel = (detail: OrderDetail) => detail.destination_label || detail.delivery_area_label || detail.delivery_address_label || detail.pickup_location_label || "";
const deliveryAddressLabel = (detail: OrderDetail) =>
  detail.delivery_address_label ||
  [detail.delivery_address_line_1, detail.delivery_address_line_2, detail.delivery_city, detail.delivery_state, detail.delivery_postcode, detail.delivery_country].filter(Boolean).join(", ");

const timelineOccurredAt = (event?: TimelineEntry | null) => event?.occurred_at || "";
const timelineActor = (event?: TimelineEntry | null) => event?.actor || event?.source || "System";
const orderCreatedAt = (detail: OrderDetail, timeline: TimelineEntry[]) => [...timeline.map(timelineOccurredAt).filter(Boolean)].sort()[0] || detail.created_at || "";
const latestSlipPrintEvent = (timeline: TimelineEntry[]) => timeline.find((event) => event.event_type === "slip_printed") || null;
const latestPickupCollectionEvent = (timeline: TimelineEntry[]) =>
  timeline.find((event) => event.event_type === "pickup_completed" || event.event_type === "pickup_collected") || null;

type PickupCollectionProof = {
  pickedUpBy: string;
  releasedBy: string;
  accepted: boolean;
  note: string;
};

const pickupProofFromNote = (note?: string | null): PickupCollectionProof => {
  const fallback: PickupCollectionProof = { pickedUpBy: "", releasedBy: "", accepted: false, note: "" };
  if (!note) return fallback;
  const parts = note.split(/\s+·\s+/).map((part) => part.trim()).filter(Boolean);
  const pickedUpBy = parts.find((part) => part.toLowerCase().startsWith("picked up by "))?.replace(/^picked up by\s+/i, "") || "";
  const releasedBy = parts.find((part) => part.toLowerCase().startsWith("released by "))?.replace(/^released by\s+/i, "") || "";
  const accepted = parts.some((part) => part.toLowerCase() === "pickup confirmation accepted by recipient");
  const noteParts = parts.filter((part) => !/^picked up by\s+/i.test(part) && !/^released by\s+/i.test(part) && part.toLowerCase() !== "pickup confirmation accepted by recipient");
  return { pickedUpBy, releasedBy, accepted, note: noteParts.join(" · ") };
};

const workflowStages = (detail: OrderDetail) => {
  const pickupLike = isStorePickup(detail);
  return [
    { key: "needs_printing", label: "Needs print" },
    { key: "ready_to_pack", label: "Packing" },
    { key: "picked", label: "QC" },
    { key: "ready", label: pickupLike ? "Pickup ready" : "Handover" },
    { key: pickupLike ? "pickup_completed" : "delivered", label: pickupLike ? "Collected" : "Delivered" },
  ];
};

const workflowIndex = (detail: OrderDetail, stages: Array<{ key: string; label: string }>) => {
  if (detail.current_status === "delivered" || detail.current_status === "pickup_completed") return stages.length - 1;
  if (detail.current_status === "delivery_exception" || detail.current_status === "in_progress" || detail.current_status === "finance_review") {
    return Math.max(0, stages.findIndex((stage) => stage.key === "ready"));
  }
  const directIndex = stages.findIndex((stage) => stage.key === detail.current_status);
  return directIndex >= 0 ? directIndex : 0;
};

const workflowFlag = (detail: OrderDetail) => {
  if (detail.current_status === "finance_review") return "Finance is holding this order until payment, settlement, or refund context is reviewed.";
  if (detail.current_status === "delivery_exception") return "Delivery has reported an issue that needs logistics follow-up before completion.";
  return "";
};

const needsManualFinancePaymentReview = (detail: OrderDetail) => {
  const latestPayment = detail.payment_snapshots?.[0] || null;
  if (detail.current_status === "finance_review") return true;
  if (!latestPayment) return true;
  if (["mismatch", "missing_reference"].includes(latestPayment.verification_status || "")) return true;
  if (["pending_settlement", "settlement_exception"].includes(latestPayment.settlement_status || "")) return true;
  return false;
};

const financeRefundReadinessCopy = (detail: OrderDetail) => {
  const latestPayment = detail.payment_snapshots?.[0] || null;
  const latestResolution = detail.resolutions?.[0] || null;
  const verifiedTargetReady = latestPayment?.verification_status === "verified" && Boolean(latestPayment?.provider_transaction_ref);
  const financeEffectCase = latestResolution && ["refund_required", "full_refund", "partial_refund"].includes(latestResolution.financial_effect_mode || "");
  if (!financeEffectCase) return "No approved refund lane is open on this order yet.";
  if (latestResolution.current_status !== "approved") return "Refund execution stays blocked until the finance-owned case is approved.";
  if (!verifiedTargetReady) return "Refund execution stays blocked until a verified payment target with provider reference is captured.";
  return "Refund target is verified. Finance can record the refund effect from this order detail page.";
};

const feedbackStars = (value: unknown) => {
  const rating = Number(value || 0);
  if (!rating) return "-";
  return "★".repeat(Math.max(0, Math.min(5, rating))) + "☆".repeat(Math.max(0, 5 - rating));
};

const getFeedbackValue = (source: unknown, key: string) =>
  source && typeof source === "object" && key in source ? (source as Record<string, unknown>)[key] : undefined;

export const OrderDetailPanel = ({ orderId, routeKind, onClose, variant = "drawer" }: Props) => {
  const { user } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [selectedAssignmentProviderCode, setSelectedAssignmentProviderCode] = useState("");
  const detailQuery = useQuery({
    queryKey: ["orders", orderId, "detail"],
    queryFn: () => api<OrderDetail>(`/orders/${orderId}`),
  });
  const timelineQuery = useQuery({
    queryKey: ["orders", orderId, "timeline"],
    queryFn: () => api<TimelineEntry[]>(`/orders/${orderId}/timeline`),
  });
  const commsQuery = useQuery({
    queryKey: ["orders", orderId, "customer-comms"],
    queryFn: async () => {
      try {
        return await api<CustomerComms>(`/orders/${orderId}/customer-comms`);
      } catch {
        return commsFallback(detailQuery.data);
      }
    },
  });
  const sourceTruthQuery = useQuery({
    queryKey: ["orders", orderId, "source-truth"],
    queryFn: () => api<OrderSourceTruth>(`/orders/${orderId}/source-truth`),
  });
  const assignmentOptionsQuery = useQuery({
    queryKey: ["deliveries", orderId, "assignment-options"],
    enabled: Boolean(orderId) && (hasPermission(user, "provider.assign") || hasPermission(user, "handover.record") || routeKind === "logistics"),
    queryFn: async () => {
      try {
        return await api<AssignmentOptionsResponse>(`/deliveries/${orderId}/assignment-options`);
      } catch {
        return { items: [] };
      }
    },
  });
  const mappingOptionsQuery = useQuery({
    queryKey: ["orders", orderId, "delivery-mapping-options"],
    enabled: Boolean(detailQuery.data && needsDeliveryMapping(detailQuery.data) && hasPermission(user, "order.reconciliation.retry")),
    queryFn: async () => {
      try {
        return await api<MappingOptionsResponse>(`/orders/${orderId}/delivery-mapping-options`);
      } catch {
        return { items: [] };
      }
    },
  });

  const actionMutation = useMutation({
    mutationFn: ({ path, payload }: { path: string; payload?: unknown }) => postJson(path, payload),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["orders"] }),
        queryClient.invalidateQueries({ queryKey: ["deliveries"] }),
        queryClient.invalidateQueries({ queryKey: ["finance"] }),
        queryClient.invalidateQueries({ queryKey: ["orders", orderId] }),
      ]);
    },
  });
  const printMutation = useMutation({
    mutationFn: async (detail: OrderDetail) => {
      const blockedReason = getPrintBlockReason(detail);
      if (blockedReason) throw new Error(`${detail.external_order_ref} cannot be printed: ${blockedReason}`);
      await openPackingSlipPdf([detail.id], "Single slip printed");
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["orders", orderId] });
      await queryClient.invalidateQueries({ queryKey: ["orders"] });
    },
  });
  const replayMutation = useMutation({
    mutationFn: () => postJson<ReplayResult>(`/orders/${orderId}/customer-comms/replay`),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["orders", orderId, "customer-comms"] });
    },
  });
  const feedbackMutation = useMutation({
    mutationFn: () => postJson<{ public_url?: string }>(`/orders/${orderId}/feedback-requests`, { trigger_event_type: detailQuery.data?.current_status || "manual" }),
    onSuccess: async (response) => {
      await queryClient.invalidateQueries({ queryKey: ["orders", orderId] });
      if (response.public_url && navigator.clipboard?.writeText) await navigator.clipboard.writeText(response.public_url);
    },
  });

  if (detailQuery.isLoading) return <LoadingState label="Loading order detail" />;
  if (detailQuery.isError) return <ErrorState message={detailQuery.error.message} onRetry={() => void detailQuery.refetch()} />;

  const detail = detailQuery.data;
  if (!detail) return null;

  const can = (permission: string) => hasPermission(user, permission);
  const canFinance = can("payment_verification.review") || can("refund.approve");
  const canUseFinanceLane = canFinanceLane(user);
  const postAction = (path: string, payload?: unknown) => actionMutation.mutate({ path, payload });
  const latestAssignment = detail.assignments[0] || null;
  const latestPayment = detail.payment_snapshots?.[0] || null;
  const timeline = timelineQuery.data || [];
  const comms = commsQuery.data;
  const sourceTruth = sourceTruthQuery.data;
  const assignmentOptions = assignmentOptionsQuery.data?.items || [];
  const selectedAssignmentOption = assignmentOptions.find((item) => item.provider_code === selectedAssignmentProviderCode) || assignmentOptions[0] || null;
  const mappingOptions = mappingOptionsQuery.data?.items || [];
  const isDeliveryOrder = fulfillmentGroup(detail.fulfillment_method_code) === "delivery";
  const isPickupOrder = isStorePickup(detail);
  const printReadiness = getPrintReadiness(detail);
  const printCount = detail.print_batch_ids?.length || 0;
  const caseId = detail.resolutions?.[0]?.id;
  const showManualReview = canUseFinanceLane && needsManualFinancePaymentReview(detail);
  const placedAt = detail.placed_at || orderCreatedAt(detail, timeline);
  const lineSubtotal = detail.lines.reduce((sum, line) => sum + Number(line.line_total_amount || 0), 0);
  const fulfillmentKind = fulfillmentGroup(detail.fulfillment_method_code);
  const destination = fulfillmentDestinationLabel(detail);
  const Wrapper = variant === "page" ? "section" : "aside";

  const workflowActions = [
    detail.current_status === "ready_to_pack" && can("order.pack.mark") ? (
      <button key="mark-picked" className="dub-button dub-button-primary order-detail-menu-action" type="button" onClick={() => postAction(`/orders/${detail.id}/mark-picked`, { note: "Packed by picker and sent for QC" })}>
        Mark picked
      </button>
    ) : null,
    detail.current_status === "picked" && can("qc.perform") ? (
      <button key="mark-ready" className="dub-button dub-button-primary order-detail-menu-action" type="button" onClick={() => postAction(`/orders/${detail.id}/mark-ready`, { qc_note: "QC passed" })}>
        Mark ready
      </button>
    ) : null,
    detail.current_status === "picked" && can("qc.perform") ? (
      <button key="rework" className="dub-button dub-button-outline order-detail-menu-action" type="button" onClick={() => postAction(`/orders/${detail.id}/return-for-rework`, { qc_note: "Returned for packing correction" })}>
        Return for rework
      </button>
    ) : null,
  ].filter(Boolean);

  const secondaryActions = [
    can("resolution.case.create") ? (
      <button
        key="cancel"
        className="dub-button dub-button-outline order-detail-menu-action"
        type="button"
        onClick={() =>
          postAction(`/orders/${detail.id}/resolution-cases`, {
            resolution_type: "cancellation",
            request_source: "customer_contact",
            request_channel: "operator",
            request_reason_code: "customer_request",
            request_reason_note: "Opened from order detail.",
            financial_effect_mode: "refund_required",
          })
        }
      >
        Open cancellation case
      </button>
    ) : null,
    canUseFinanceLane && detail.current_status !== "finance_review" ? (
      <button key="finance" className="dub-button dub-button-outline order-detail-menu-action" type="button" onClick={() => postAction(`/orders/${detail.id}/send-to-finance-review`, { note: "Flagged for finance-side review from Cart Titan." })}>
        Send to finance review
      </button>
    ) : null,
    caseId && canFinance ? (
      <button key="approve" className="dub-button dub-button-outline order-detail-menu-action" type="button" onClick={() => postAction(`/resolution-cases/${caseId}/approve`, { note: "Approved from Cart Titan", customer_visible_outcome: "Approved" })}>
        Approve case
      </button>
    ) : null,
    caseId && canFinance ? (
      <button key="refund" className="dub-button dub-button-outline order-detail-menu-action" type="button" onClick={() => postAction(`/resolution-cases/${caseId}/effects`, { effect_type: "refund", effect_status: "succeeded", target_system: "manual_finance", target_reference: latestPayment?.provider_transaction_ref || null, note: "Refund/reversal recorded by finance." })}>
        Record refund
      </button>
    ) : null,
  ].filter(Boolean);

  const actionMenuVisible = workflowActions.length || secondaryActions.length || (can("print_batch.create") && printCount) || canUseFinanceLane || showManualReview;

  const renderActionMenu = () =>
    actionMenuVisible ? (
      <CloseableDetails className="order-detail-menu" dataset={{ "data-order-action-menu": "" }}>
        <summary className="dub-button dub-button-outline compact-btn order-detail-actions-trigger" aria-label="Order actions">
          <MoreHorizontal size={16} />
          Actions
        </summary>
        <div className="order-detail-menu-panel">
          {workflowActions.length ? (
            <div className="order-detail-menu-group">
              <p className="order-detail-menu-label">Workflow actions</p>
              <div className="order-detail-menu-stack">{workflowActions}</div>
            </div>
          ) : null}
          {secondaryActions.length ? (
            <div className="order-detail-menu-group">
              <p className="order-detail-menu-label">Cases and exceptions</p>
              <div className="order-detail-menu-stack">{secondaryActions}</div>
            </div>
          ) : null}
          {can("print_batch.create") && printCount ? (
            <details className="order-detail-menu-disclosure" data-slip-tools>
              <summary>Packing slip tools</summary>
              <div className="order-detail-menu-copy">View the latest printed slip from here.</div>
              <div className="order-detail-menu-stack">
                <button className="dub-button dub-button-outline order-detail-menu-action" type="button" onClick={() => printMutation.mutate(detail)}>View slip</button>
              </div>
            </details>
          ) : null}
          {canUseFinanceLane ? (
            <details className="order-detail-menu-disclosure" data-finance-note-panel>
              <summary>Finance note</summary>
              <form
                className="detail-note-form order-detail-note-form order-detail-menu-form"
                onSubmit={(event) => {
                  event.preventDefault();
                  const form = new FormData(event.currentTarget);
                  postAction(`/orders/${detail.id}/finance-notes`, { note: String(form.get("note") || "") });
                  event.currentTarget.reset();
                }}
              >
                <label>Finance note<textarea name="note" rows={4} maxLength={500} placeholder="Add a note explaining this finance step..." /></label>
                <div className="detail-note-meta"><span className="detail-note-counter">0 / 500</span></div>
                <div className="detail-form-actions"><button className="dub-button dub-button-outline" type="submit">Save finance note</button></div>
              </form>
            </details>
          ) : null}
          {showManualReview ? (
            <details className="order-detail-menu-disclosure" data-finance-tools>
              <summary>Manual payment review exception</summary>
              <div className="order-detail-menu-copy">Use this only when Ymir or the payment relay has not yet populated the right payment or settlement truth.</div>
              <form
                className="detail-form-grid order-detail-menu-form"
                onSubmit={(event) => {
                  event.preventDefault();
                  const form = new FormData(event.currentTarget);
                  postAction(`/orders/${detail.id}/payment-snapshots`, {
                    payment_provider_code: latestPayment?.payment_provider_code || "manual_review",
                    payment_method_code: String(form.get("payment_method_code") || "card"),
                    provider_transaction_ref: String(form.get("provider_transaction_ref") || "") || null,
                    amount_captured: Number(form.get("amount_captured") || 0),
                    currency_code: String(form.get("currency_code") || detail.currency_code || "NGN"),
                    payment_status: String(form.get("payment_status") || "success"),
                    verification_status: String(form.get("verification_status") || "verified"),
                    settlement_status: String(form.get("settlement_status") || "") || null,
                    verification_source: "cart_titan_finance_review",
                  });
                }}
              >
                <div className="detail-system-copy detail-form-span"><strong>Provider source</strong><span>Manual review is inferred by Cart Titan for this tool. Provider code is not operator-editable here.</span></div>
                <label>Payment method<select name="payment_method_code" defaultValue={latestPayment?.payment_method_code || "card"}>{financePaymentMethodOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select></label>
                <label>Provider reference<input name="provider_transaction_ref" defaultValue={latestPayment?.provider_transaction_ref || ""} /></label>
                <label className="detail-form-span">Captured amount<div className="money-input-row"><select name="currency_code" defaultValue={detail.currency_code || latestPayment?.currency_code || "NGN"}>{financeCurrencyOptions.map((value) => <option key={value} value={value}>{value}</option>)}</select><input name="amount_captured" type="number" inputMode="decimal" min="0" step="0.01" defaultValue={latestPayment?.amount_captured || ""} placeholder="0.00" /></div></label>
                <label>Verification<select name="verification_status" defaultValue={latestPayment?.verification_status || "verified"}><option value="verified">Verified</option><option value="mismatch">Mismatch</option><option value="missing_reference">Missing reference</option></select></label>
                <label>Payment state<select name="payment_status" defaultValue={latestPayment?.payment_status || "success"}>{financePaymentStatusOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select></label>
                <label>Settlement state<select name="settlement_status" defaultValue={latestPayment?.settlement_status || ""}>{financeSettlementStatusOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select></label>
                <div className="detail-form-actions"><button className="dub-button dub-button-primary" type="submit">Record payment review</button></div>
              </form>
            </details>
          ) : null}
        </div>
      </CloseableDetails>
    ) : null;

  const renderWorkflowCard = () => {
    const stages = workflowStages(detail);
    const currentIndex = workflowIndex(detail, stages);
    const flag = workflowFlag(detail);
    return (
      <section className="order-detail-card">
        <div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={Activity} tone="amber" /><h3>Workflow state</h3></div></div>
        <div className="order-detail-copy-stack"><strong>{statusLabel(detail.current_status)}</strong><span>{workflowStatusDescriptions[detail.current_status] || "Operational status currently active on this order."}</span></div>
        <div className="ct-rail" aria-label="Order workflow progress">
          {stages.map((stage, index) => {
            const tone = index < currentIndex ? "done" : index === currentIndex ? "current" : "";
            return <div key={stage.key} className={`ct-rail-node ${tone}`}><span className="ct-rail-line" /><span className="ct-rail-dot" /><span className="ct-rail-label">{stage.label}</span></div>;
          })}
        </div>
        {flag ? <div className="ct-rail-flagged">{flag}</div> : null}
      </section>
    );
  };

  const renderItemsCard = () => (
    <section className="order-detail-card">
      <div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={Package} tone="purple" /><h3>Items</h3></div><span className="card-title-count">{detail.lines.length} item{detail.lines.length === 1 ? "" : "s"}</span></div>
      <div className="ct-item-list">
        {detail.lines.map((line) => (
          <div key={line.id} className="ct-item-row">
            <div><div className="ct-item-name">{line.product_name_snapshot || line.sku || line.id || "Item"}</div><div className="ct-item-variant">{line.variant_name_snapshot || "No variant captured"}</div></div>
            <div className="ct-item-metrics"><span className="ct-item-qty">Qty {line.quantity_ordered}</span><span className="ct-item-total">{money(line.line_total_amount)}</span></div>
          </div>
        ))}
      </div>
      <div className="ct-subtotal-row"><span>Items subtotal</span><strong>{money(lineSubtotal)}</strong></div>
      <div className="ct-subtotal-row"><span>Delivery charge</span><strong>{money(detail.checkout_delivery_charge_amount || 0)}</strong></div>
      <div className="ct-subtotal-row is-grand"><span>Order total</span><strong>{money(detail.order_total_amount)}</strong></div>
    </section>
  );

  const renderEvidenceTile = (label: string, value: string | number, className = "") => <article className="ct-evidence-tile"><span className="ct-evidence-key">{label}</span><strong className={className}>{value}</strong></article>;

  const renderPaymentEvidenceCard = () => (
    <section className="order-detail-card">
      <div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={CreditCard} tone="amber" /><h3>Payment evidence</h3></div></div>
      {latestPayment ? (
        <div className="ct-evidence-grid">
          {renderEvidenceTile("Provider", titleCase(latestPayment.payment_provider_code || "manual review"))}
          {renderEvidenceTile("Verification", titleCase(latestPayment.verification_status || "verified"))}
          {renderEvidenceTile("Payment state", titleCase(latestPayment.payment_status || detail.payment_state || "unknown"))}
          {renderEvidenceTile("Settlement", titleCase(latestPayment.settlement_status || "not_captured_yet"))}
          {renderEvidenceTile("Reference", latestPayment.provider_transaction_ref || "No reference captured", "ct-mono")}
          {renderEvidenceTile("Captured amount", money(latestPayment.amount_captured || detail.order_total_amount))}
        </div>
      ) : <div className="ct-detail-note"><strong>No payment evidence captured yet</strong><span>Use the finance tools in the top-right menu only if Ymir or the payment relay has not yet written the payment truth.</span></div>}
    </section>
  );

  const renderDeliveryWorkspace = () => {
    if (isPickupOrder) {
      const canSendPickupEmail = detail.current_status === "ready" && can("pickup.notification.send");
      const canMarkCollected = detail.current_status === "ready" && can("pickup.collection.record");
      return (
        <section className="order-detail-card">
          <div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={MapPin} tone="green" /><h3>Pickup collection</h3></div></div>
          <div className="ct-detail-rows"><div className="ct-detail-row"><span>Pickup point</span><strong>{detail.pickup_location_label || detail.route_name || "Store pickup"}</strong></div><div className="ct-detail-row"><span>Collection state</span><strong>{detail.current_status === "ready" ? "Ready for customer collection" : "Pickup route active"}</strong></div></div>
          {canSendPickupEmail ? (
            <form className="detail-form-grid" onSubmit={(event) => { event.preventDefault(); const form = new FormData(event.currentTarget); postAction(`/deliveries/${detail.id}/pickup-notification`, { note: String(form.get("note") || "") || `Pickup ready for collection at ${detail.pickup_location_label || detail.route_name || "store"}` }); }}>
              <label>Pickup note<input name="note" placeholder={`Pickup ready for collection at ${detail.pickup_location_label || detail.route_name || "store"}`} /></label>
              <div className="detail-form-actions detail-form-actions-span"><button className="dub-button dub-button-outline" type="submit">Send pickup email</button></div>
            </form>
          ) : null}
          {canMarkCollected ? <div className="detail-form-actions"><button className="dub-button dub-button-primary" type="button" disabled={actionMutation.isPending} onClick={() => postAction(`/deliveries/${detail.id}/pickup-complete`, { note: "Pickup completed by operator." })}>Complete pickup</button></div> : null}
        </section>
      );
    }

    const requiredMethod = assignmentOptionsQuery.data?.required_fulfillment_method_code;
    const canAssignProvider = detail.current_status === "ready" && can("provider.assign");
    const canRecordHandover = detail.current_status === "ready" && can("handover.record");
    const canRecordDeliveryUpdate = ["in_progress", "delivery_exception"].includes(detail.current_status) && (can("provider_status.update") || can("delivery_cost.record"));
    const selectedProvider = latestAssignment ? assignmentOptions.find((item) => item.provider_code === latestAssignment.provider_code) || latestAssignment : selectedAssignmentOption;
    if (!canAssignProvider && !canRecordHandover && !canRecordDeliveryUpdate && !latestAssignment) return null;

    return (
      <section className="order-detail-card">
        <div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={Truck} tone="green" /><h3>Logistics dispatch</h3></div></div>
        {latestAssignment ? <div className="ct-detail-rows"><div className="ct-detail-row"><span>Provider</span><strong>{latestAssignment.provider_name || titleCase(latestAssignment.provider_code)}</strong></div><div className="ct-detail-row"><span>Mode</span><strong>{providerModeLabel(selectedProvider)}</strong></div><div className="ct-detail-row"><span>Estimated cost</span><strong>{latestAssignment.estimated_delivery_cost_amount ? money(latestAssignment.estimated_delivery_cost_amount) : "No estimate yet"}</strong></div><div className="ct-detail-row"><span>Final cost</span><strong>{latestAssignment.actual_delivery_cost_amount ? money(latestAssignment.actual_delivery_cost_amount) : "Not recorded yet"}</strong></div></div> : null}
        {canAssignProvider && !latestAssignment ? (
          <form className="detail-form-grid" onSubmit={(event) => { event.preventDefault(); const form = new FormData(event.currentTarget); const providerCode = String(form.get("provider_code") || ""); const selected = assignmentOptions.find((option) => option.provider_code === providerCode); if (!selected) return; postAction(`/deliveries/${detail.id}/assign-provider`, { provider_code: selected.provider_code, provider_mode: selected.provider_mode, estimated_delivery_cost_amount: String(form.get("estimated_delivery_cost_amount") || "") || null, note: String(form.get("note") || "") || null }); }}>
            <label>Approved provider<select name="provider_code" disabled={!assignmentOptions.length} required value={selectedAssignmentOption?.provider_code || ""} onChange={(event) => setSelectedAssignmentProviderCode(event.target.value)}>{assignmentOptions.length ? assignmentOptions.map((item) => <option key={item.provider_code} value={item.provider_code}>{item.provider_name} · {titleCase(item.provider_mode)}</option>) : <option value="">No approved providers available</option>}</select></label>
            <label>Provider mode<input name="provider_mode" value={selectedAssignmentOption?.provider_mode || ""} readOnly /></label>
            <label>Estimated delivery cost<input name="estimated_delivery_cost_amount" type="number" min="0" step="0.01" placeholder="3200.00" /></label>
            <label>Dispatch note<input name="note" placeholder="Assign based on approved route and availability" /></label>
            <div className="detail-form-actions detail-form-actions-span"><button className="dub-button dub-button-primary" type="submit" disabled={!assignmentOptions.length || actionMutation.isPending}>Assign provider</button></div>
          </form>
        ) : null}
        {canRecordHandover && latestAssignment ? (
          <form className="detail-form-grid" onSubmit={(event) => { event.preventDefault(); const form = new FormData(event.currentTarget); postAction(`/deliveries/${detail.id}/handover`, { handover_mode: "provider_dispatch", handover_party_type: "provider", handover_party_ref: String(form.get("handover_party_ref") || latestAssignment.provider_code), note: String(form.get("note") || "") || null }); }}>
            <input type="hidden" name="handover_mode" value="provider_dispatch" /><input type="hidden" name="handover_party_type" value="provider" />
            <label>Handover reference<input name="handover_party_ref" defaultValue={latestAssignment.provider_code || ""} placeholder="Provider rider or desk ref" /></label>
            <label>Handover note<input name="note" placeholder="Bag handed to provider and customer dispatch update queued" /></label>
            <div className="detail-form-actions detail-form-actions-span"><button className="dub-button dub-button-outline" type="submit" disabled={actionMutation.isPending}>Start delivery</button></div>
          </form>
        ) : null}
        {canRecordDeliveryUpdate && latestAssignment ? (
          <form className="detail-form-grid" onSubmit={(event) => { event.preventDefault(); const form = new FormData(event.currentTarget); const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null; const mappedInternalStatus = submitter?.value === "delivery_exception" ? "delivery_exception" : "delivered"; postAction(`/deliveries/${detail.id}/status-updates`, { provider_code: latestAssignment.provider_code, provider_assignment_id: latestAssignment.id, update_source_type: "internal_manual", provider_status_code: mappedInternalStatus === "delivered" ? "delivered" : "issue_reported", mapped_internal_status: mappedInternalStatus, submitted_by_ref: user?.email || "", submitted_by_display: user?.name || "", status_note: String(form.get("status_note") || "") || (mappedInternalStatus === "delivered" ? "Marked delivered by operator" : "Delivery exception recorded"), actual_delivery_cost_amount: String(form.get("actual_delivery_cost_amount") || "") || null }); }}>
            <input type="hidden" name="provider_code" value={latestAssignment.provider_code} /><input type="hidden" name="provider_assignment_id" value={latestAssignment.id} />
            <label>Final provider cost<input name="actual_delivery_cost_amount" type="number" min="0" step="0.01" placeholder="3200.00" defaultValue={latestAssignment.actual_delivery_cost_amount || ""} /></label>
            <label>Update note<input name="status_note" placeholder="Delivered to customer or explain the issue reported" /></label>
            <div className="detail-form-actions detail-form-actions-span"><button className="dub-button dub-button-primary" type="submit" name="intent" value="delivered" disabled={actionMutation.isPending}>Mark delivered</button><button className="dub-button dub-button-outline" type="submit" name="intent" value="delivery_exception" disabled={actionMutation.isPending}>Report issue</button></div>
          </form>
        ) : null}
        {canAssignProvider && !assignmentOptions.length ? <p className="muted order-detail-footnote">No approved and compatible providers are available for this route yet. Approve or complete a provider record first.</p> : null}
        {requiredMethod ? <p className="muted order-detail-footnote">Required fulfillment method: {titleCase(requiredMethod)}</p> : null}
        <p className="muted order-detail-footnote">Starting delivery automatically queues the delivery-side customer dispatch update for provider-delivery routes.</p>
      </section>
    );
  };

  const renderMappingRepair = () =>
    needsDeliveryMapping(detail) && can("order.reconciliation.retry") ? (
      <section className="order-detail-card">
        <div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={Wrench} tone="orange" /><h3>Delivery mapping repair</h3></div></div>
        <p className="muted">Repair the missing area/coverage mapping before the order moves further through dispatch.</p>
        <form className="detail-form-grid" onSubmit={(event) => { event.preventDefault(); const form = new FormData(event.currentTarget); const selected = mappingOptions.find((option) => `${option.delivery_area_code}|${option.coverage_code}` === String(form.get("mapping_key") || "")); if (!selected) return; postAction(`/orders/${detail.id}/delivery-mapping`, { delivery_area_code: selected.delivery_area_code, coverage_code: selected.coverage_code, note: String(form.get("note") || "") || null }); }}>
          <label className="settings-form-span">Mapping<select name="mapping_key" required><option value="">Select coverage mapping</option>{mappingOptions.map((option) => <option key={`${option.delivery_area_code}|${option.coverage_code}`} value={`${option.delivery_area_code}|${option.coverage_code}`}>{option.delivery_area_label || option.delivery_area_code} · {option.coverage_label || option.coverage_code}</option>)}</select></label>
          <label className="settings-form-span">Note<textarea name="note" rows={3} placeholder="Mapping repair note" /></label>
          <button className="dub-button dub-button-outline" type="submit" disabled={actionMutation.isPending || !mappingOptions.length}>Save mapping</button>
        </form>
      </section>
    ) : null;

  const renderSourceTruthSection = () => {
    if (sourceTruthQuery.isLoading) {
      return <section className="order-detail-card"><div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={Route} tone="blue" /><h3>Source truth</h3></div></div><div className="ct-detail-note"><strong>Loading source truth</strong><span>Checking Ymir for the current Woo status and source snapshot.</span></div></section>;
    }
    if (!sourceTruth || sourceTruth.status !== "available") {
      return <section className="order-detail-card"><div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={Route} tone="blue" /><h3>Source truth</h3></div></div><div className="ct-detail-note"><strong>Unavailable right now</strong><span>{sourceTruth?.unavailable_reason || sourceTruthQuery.error?.message || "Ymir source truth is temporarily unavailable."}</span></div></section>;
    }
    const mismatchReasons = sourceTruth.mismatch_reasons || [];
    return (
      <section className="order-detail-card">
        <div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={Route} tone="blue" /><h3>Source truth</h3></div>{mismatchReasons.length ? <span className="order-feedback-status coral">Mismatch</span> : <span className="order-feedback-status teal">Matched</span>}</div>
        <div className="ct-evidence-grid">
          {renderEvidenceTile("Woo status", statusLabel(sourceTruth.source_status || "unknown"))}
          {renderEvidenceTile("Woo total", sourceTruth.source_total_amount != null ? money(sourceTruth.source_total_amount) : "Not captured")}
          {renderEvidenceTile("Cart total", money(sourceTruth.cart_total_amount))}
          {renderEvidenceTile("Woo lines", sourceTruth.source_line_count)}
          {renderEvidenceTile("Cart lines", sourceTruth.cart_line_count)}
          {renderEvidenceTile("Woo modified", dateTime(sourceTruth.source_modified_at))}
        </div>
        {mismatchReasons.length ? <div className="ct-detail-note coral"><strong>Mismatch found</strong><span>{mismatchReasons.map((reason) => sourceReconciliationReasonLabels[reason] || titleCase(reason)).join(" ")}</span></div> : null}
        {sourceTruth.source_paid_at ? <p className="muted order-detail-footnote">Woo paid at {dateTime(sourceTruth.source_paid_at)}.</p> : null}
        {sourceTruth.notes.length ? (
          <div className="ct-audit-list ct-source-note-list">
            {sourceTruth.notes.slice(0, 5).map((note, index) => (
              <article className="ct-audit-item" key={`${note.occurred_at || "source"}-${index}`}><span className="ct-audit-dot" /><div><div className="ct-audit-label">{note.author || "WooCommerce"}</div><div className="ct-audit-meta">{dateTime(note.occurred_at)}</div><p className="audit-note">{note.note}</p></div></article>
            ))}
          </div>
        ) : null}
      </section>
    );
  };

  const renderCustomerCommsSection = () => {
    if (!comms) {
      return <section className="order-detail-card"><div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={Mail} tone="blue" /><h3>Customer comms</h3></div></div><div className="ct-detail-note"><strong>Loading customer comms</strong><span>Checking Ymir for live customer-facing email history on this order.</span></div></section>;
    }
    const isAvailable = comms.status === "available" || comms.status === "ok";
    const summary = isAvailable ? comms.summary || commsFallback(detail).summary : null;
    const latestItem = isAvailable ? comms.items?.[0] || null : null;
    const stats = isAvailable ? { sent: summary?.sent ?? 0, retryable: summary?.retryable || summary?.failed || 0, inFlight: (summary?.pending || 0) + (summary?.processing || 0), latestStatus: latestItem ? titleCase(latestItem.status) : "No activity" } : { sent: "Unavailable", retryable: "Unavailable", inFlight: "Unavailable", latestStatus: "Bridge unavailable" };
    return (
      <section className="order-detail-card">
        <div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={Mail} tone="blue" /><h3>Customer comms</h3></div><button className="dub-button dub-button-outline compact-btn" type="button" onClick={() => navigate(`/customer-comms?order=${detail.id}`)}>Open message page</button></div>
        <div className="ct-comms-stats"><div className="ct-comms-stat"><b>{stats.sent}</b>Delivered</div><div className="ct-comms-stat"><b>{stats.retryable}</b>Needs retry</div><div className="ct-comms-stat"><b>{stats.inFlight}</b>In flight</div><div className="ct-comms-stat"><b>{stats.latestStatus}</b>Latest status</div></div>
        {comms.source_ref ? <p className="muted order-detail-footnote"><span className="ct-mono">Ymir source ref: {comms.source_ref}</span></p> : null}
        {!isAvailable ? <div className="ct-detail-note"><strong>Unavailable right now</strong><span>{comms.unavailable_reason || "Customer comms are temporarily unavailable from Ymir."}</span></div> : !comms.items?.length ? <div className="ct-detail-note"><strong>No emails recorded yet</strong><span>Ymir has no persisted email notifications for this order at the moment.</span></div> : latestItem ? (
          <>
            <article className="ct-email-card"><div className="ct-email-top"><span>{latestItem.event_label || titleCase(latestItem.event_type)}</span><span>{titleCase(latestItem.status)}</span></div><div className="muted">{latestItem.subject || "No subject captured"}</div><div className="muted">{latestItem.recipient_email || comms.customer_email || "No recipient email"}</div></article>
            <div className="ct-detail-rows"><div className="ct-detail-row"><span>Attempts</span><strong>{latestItem.attempt_count} / {latestItem.max_attempts}</strong></div><div className="ct-detail-row"><span>Last attempt</span><strong>{dateTime(latestItem.last_attempted_at || latestItem.created_at)}</strong></div>{latestItem.next_attempt_at ? <div className="ct-detail-row"><span>Next automatic retry</span><strong>{dateTime(latestItem.next_attempt_at)}</strong></div> : null}</div>
            {latestItem.failure_reason ? <div className="ct-detail-note"><strong>Last failure</strong><span>{latestItem.failure_reason}</span></div> : null}
            {latestItem.can_retry ? <div className="detail-form-actions"><button className="dub-button dub-button-outline" type="button" disabled={replayMutation.isPending} onClick={() => replayMutation.mutate()}>Retry email</button></div> : null}
            {comms.items.length > 1 ? <p className="muted order-detail-footnote">Open the message page to inspect the full notification history for this order.</p> : null}
          </>
        ) : null}
      </section>
    );
  };

  const renderOrderFeedbackSection = () => {
    const feedback = detail.feedback || {};
    const request = feedback.request || null;
    const response = feedback.response || null;
    const media = feedback.media || [];
    if (!request) {
      return <section className="order-detail-card"><div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={MessageSquare} tone="blue" /><h3>Order feedback</h3></div><button className="dub-button dub-button-outline compact-btn" type="button" disabled={feedbackMutation.isPending} onClick={() => feedbackMutation.mutate()}>Create link</button></div><div className="ct-detail-note"><strong>No order feedback link yet</strong><span>Create one manually, or let Cart Titan request it automatically after delivery or pickup completion.</span></div></section>;
    }
    const statusTone = request.status === "submitted" ? "teal" : request.status === "expired" || request.status === "send_failed" ? "coral" : "";
    return (
      <section className="order-detail-card">
        <div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={MessageSquare} tone="blue" /><h3>Order feedback</h3></div><span className={`order-feedback-status ${statusTone}`}>{titleCase(request.status)}</span></div>
        <div className="ct-comms-stats"><div className="ct-comms-stat"><b>{dateTime(getFeedbackValue(request, "sent_at"))}</b>Sent</div><div className="ct-comms-stat"><b>{dateTime(getFeedbackValue(request, "opened_at"))}</b>Opened</div><div className="ct-comms-stat"><b>{dateTime(getFeedbackValue(request, "submitted_at"))}</b>Submitted</div><div className="ct-comms-stat"><b>{dateTime(getFeedbackValue(request, "expires_at"))}</b>Expires</div></div>
        {response ? <><div className="order-feedback-rating-row"><span>Overall</span><strong>{feedbackStars(getFeedbackValue(response, "overall_rating") || response.rating)}</strong></div><div className="order-feedback-mini-grid"><span>Delivery {feedbackStars(getFeedbackValue(response, "delivery_rating"))}</span><span>Quality {feedbackStars(getFeedbackValue(response, "order_quality_rating"))}</span><span>Packaging {feedbackStars(getFeedbackValue(response, "packaging_rating"))}</span><span>Accuracy {feedbackStars(getFeedbackValue(response, "item_accuracy_rating"))}</span></div>{getFeedbackValue(response, "issue_category") ? <div className="ct-detail-note coral"><strong>Issue</strong><span>{String(getFeedbackValue(response, "issue_category"))}</span></div> : null}{response.comments ? <div className="order-feedback-comment">{response.comments}</div> : null}{media.length ? <div className="order-feedback-media-list"><div className="order-feedback-media-head">{media.length} attachment{media.length === 1 ? "" : "s"}</div>{media.map((item) => { const url = item.url || String(getFeedbackValue(item, "storage_url") || ""); const mediaKind = String(getFeedbackValue(item, "media_kind") || item.label || "media"); return <a key={item.id || url} href={url} target="_blank" rel="noreferrer"><span>{item.file_name || titleCase(mediaKind)}</span><strong>{titleCase(mediaKind)}</strong></a>; })}</div> : null}</> : <div className="ct-detail-note"><strong>Waiting for submission</strong><span>The feedback link has been generated but the customer has not submitted it yet.</span></div>}
        <div className="detail-form-actions">{request.public_url ? <button className="dub-button dub-button-outline" type="button" onClick={() => navigator.clipboard?.writeText(request.public_url || "")}>Copy link</button> : null}<button className="dub-button dub-button-outline" type="button" disabled={feedbackMutation.isPending} onClick={() => feedbackMutation.mutate()}>Create new link</button></div>
      </section>
    );
  };

  const renderFinanceWorkspace = () => {
    if (!canUseFinanceLane) return null;
    const laneState = detail.current_status === "finance_review" ? "Finance is actively holding this order." : "No active finance hold is open on this order.";
    const actionHint = caseId ? "Use the top-right action menu for payment review, refund effect, and finance notes on the open case." : "Finance actions stay in the top-right action menu when a payment exception, settlement issue, or refund case exists.";
    return <section className="order-detail-card"><div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={ShieldCheck} tone="orange" /><h3>Finance review</h3></div></div><div className="order-detail-copy-stack"><strong>{laneState}</strong><span>{financeRefundReadinessCopy(detail)}</span></div><p className="ct-finance-note">{actionHint}</p>{caseId ? <div className="ct-detail-note"><strong>Open finance case</strong><span>This order already has a finance-relevant case open and is visible only to finance and admin roles.</span></div> : null}</section>;
  };

  const renderSlipWorkspace = () => {
    if (!can("print_batch.create")) return null;
    const latestPrintEvent = latestSlipPrintEvent(timeline);
    return <section className="order-detail-card"><div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={FileText} tone="blue" /><h3>Packing slip</h3></div></div><div className="ct-detail-rows"><div className={`ct-detail-row ct-detail-row-print-${printReadiness.state}`}><span>Slip status</span><strong>{printReadiness.state === "printed" ? `Printed ${printCount} time${printCount === 1 ? "" : "s"}` : printReadiness.label}</strong></div><div className="ct-detail-row"><span>Last print</span><strong>{latestPrintEvent ? dateTime(timelineOccurredAt(latestPrintEvent)) : printReadiness.state === "blocked" ? "Printing is blocked until the issue below is resolved." : "Use the top-right actions menu to print the first slip."}</strong></div></div>{printReadiness.reason ? <div className="ct-detail-note ct-detail-note-print-blocked"><strong>Printing blocked</strong><span>{printReadiness.reason}</span></div> : null}</section>;
  };

  const renderFulfillmentCard = () => (
    <section className="order-detail-card">
      <div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={Route} tone="green" /><h3>Fulfillment</h3></div></div>
      <div className="ct-detail-rows">
        <div className="ct-detail-row"><span>Fulfillment path</span><strong>{fulfillmentLabel(detail)}</strong></div>
        <div className="ct-detail-row"><span>{isDeliveryOrder ? "Delivery option" : "Collection option"}</span><strong>{fulfillmentOptionLabel(detail)}</strong></div>
        <div className="ct-detail-row"><span>{isDeliveryOrder ? "Delivery area" : "Pickup point"}</span><strong>{isDeliveryOrder ? detail.delivery_area_label || detail.delivery_area_code || "No delivery area captured" : detail.pickup_location_label || detail.route_name || "Pickup point not captured"}</strong></div>
        {isDeliveryOrder ? <div className="ct-detail-row"><span>Delivery address</span><strong>{deliveryAddressLabel(detail) || "No address captured"}</strong></div> : null}
        {isDeliveryOrder && detail.coverage_code ? <div className="ct-detail-row"><span>Delivery zone code</span><strong>{detail.coverage_code}</strong></div> : null}
      </div>
    </section>
  );

  const renderPickupProofCard = () => {
    if (!isPickupOrder) return null;
    const collectionEvent = latestPickupCollectionEvent(timeline);
    if (!collectionEvent && detail.current_status !== "pickup_completed") return null;
    const proof = pickupProofFromNote(collectionEvent?.note);
    return (
      <section className="order-detail-card">
        <div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={ShieldCheck} tone="green" /><h3>Pickup proof</h3></div></div>
        <div className="ct-detail-rows">
          <div className="ct-detail-row"><span>Picked up at</span><strong>{collectionEvent ? dateTime(timelineOccurredAt(collectionEvent)) : "Pickup completed"}</strong></div>
          <div className="ct-detail-row"><span>Picked up by</span><strong>{proof.pickedUpBy || "Not captured"}</strong></div>
          <div className="ct-detail-row"><span>Released by</span><strong>{proof.releasedBy || timelineActor(collectionEvent) || "System"}</strong></div>
          <div className="ct-detail-row"><span>Acceptance</span><strong>{proof.accepted ? "Accepted by recipient" : "Not captured"}</strong></div>
        </div>
        {proof.note ? <div className="ct-detail-note"><strong>Pickup note</strong><span>{proof.note}</span></div> : null}
      </section>
    );
  };

  const renderAuditTimeline = () => {
    if (!timeline.length) return <p className="muted">No audit history yet.</p>;
    const sourceReconciliationResolved =
      !detail.reconciliation_block_reasons.length && timeline.some((event) => event.event_type === "source_reconciliation_resolved");
    return <div className="ct-audit-list">{timeline.map((event, index) => {
      const note = timelineNote(event, { sourceReconciliationResolved });
      return <article className="ct-audit-item" key={`${event.event_type}-${event.occurred_at}-${index}`}><span className="ct-audit-dot" /><div><div className="ct-audit-label">{timelineEventLabels[event.event_type] || titleCase(event.event_type)}</div><div className="ct-audit-meta">{timelineActor(event)} · {dateTime(timelineOccurredAt(event))}{event.from_status && event.to_status ? <> · <span className="audit-transition">{titleCase(event.from_status)} → {titleCase(event.to_status)}</span></> : null}</div>{note ? <p className="audit-note">{note}</p> : null}</div></article>;
    })}</div>;
  };

  return (
    <Wrapper className={variant === "page" ? "ct-order-detail-page" : "drawer drawer-enter ct-order-drawer"} data-route-detail={routeKind}>
      {variant === "page" ? <div className="ct-order-detail-topbar"><button className="ct-back-link" type="button" onClick={onClose}><ArrowLeft size={15} />Back to {routeKind === "logistics" ? "logistics" : routeKind === "finance" ? "finance review" : "orders"}</button><div className="ct-detail-crumb">Order / <b>{detail.external_order_ref}</b></div></div> : null}
      <div className="ct-id-band">
        <div className="ct-id-top">
          <div className="ct-chip-strip"><span className="ct-chip ct-chip-muted">{detail.external_order_ref}</span><span className="ct-chip ct-chip-status">{statusLabel(detail.current_status)}</span><span className={`ct-chip ct-chip-${fulfillmentKind}`}>{fulfillmentLabel(detail)}</span></div>
          <div className="ct-id-actions">
            {can("print_batch.create") ? <button className={`dub-button dub-button-outline compact-btn ct-id-print-btn ${printReadiness.state === "blocked" ? "ct-id-print-btn-blocked" : ""}`} disabled={printMutation.isPending || printReadiness.state === "blocked"} title={printReadiness.reason || undefined} onClick={() => printMutation.mutate(detail)}><Printer size={14} />{printReadiness.state === "blocked" ? "Printing blocked" : printCount ? "Reprint slip" : "Print slip"}</button> : null}
            {renderActionMenu()}
            <button className="icon-btn" type="button" onClick={onClose} aria-label="Close order detail"><X size={15} /></button>
          </div>
        </div>
        <div className="ct-id-customer">{detail.customer_name_snapshot}</div>
        <div className="ct-id-meta"><span><b>Total</b> {money(detail.order_total_amount)}</span><span><b>Placed</b> {dateTime(placedAt)}</span><span><b>Channel</b> {titleCase(detail.channel_code)}</span>{destination ? <span><b>{fulfillmentKind === "delivery" ? "Destination" : "Pickup point"}</b> {destination}</span> : null}{detail.odoo_sale_order_ref ? <span><b>Odoo sale</b> {detail.odoo_sale_order_ref}</span> : null}<span><b>Cart Titan ID</b> <span className="ct-mono">{detail.id}</span></span><button className="icon-btn order-detail-copy-btn" type="button" onClick={() => navigator.clipboard?.writeText(detail.id)} aria-label="Copy Cart Titan ID"><Copy size={13} /></button></div>
      </div>
      {variant === "page" ? <nav className="ct-order-detail-tabs" aria-label="Order detail sections"><a href="#sec-workflow">Workflow</a><a href="#sec-source">Source truth</a><a href="#sec-items">Items</a><a href="#sec-payment">Payment</a><a href="#sec-comms">Customer comms</a><a href="#sec-finance">Finance review</a><a href="#sec-feedback">Feedback</a><a href="#sec-slip">Packing slip</a><a href="#sec-audit">Audit history</a></nav> : null}
      <div className={variant === "page" ? "ct-order-detail-page-body" : "ct-order-drawer-scroll"}>
        <main className="ct-order-detail-main">
          {actionMutation.isError ? <p className="form-error">{actionMutation.error.message}</p> : null}
          {printMutation.isError ? <p className="form-error">{printMutation.error.message}</p> : null}
          {replayMutation.isError ? <p className="form-error">{replayMutation.error.message}</p> : null}
          {feedbackMutation.isError ? <p className="form-error">{feedbackMutation.error.message}</p> : null}
          <div id="sec-workflow">{renderWorkflowCard()}</div>
          <div id="sec-source">{renderSourceTruthSection()}</div>
          <div id="sec-items">{renderItemsCard()}</div>
          <div id="sec-payment">{renderPaymentEvidenceCard()}</div>
          {renderDeliveryWorkspace()}
          {renderMappingRepair()}
          <div id="sec-comms">{renderCustomerCommsSection()}</div>
          <div id="sec-feedback">{renderOrderFeedbackSection()}</div>
          <div id="sec-finance">{renderFinanceWorkspace()}</div>
        </main>
        <aside className="ct-order-detail-side">
          <div id="sec-slip">{renderSlipWorkspace()}</div>
          {renderFulfillmentCard()}
          {renderPickupProofCard()}
          <div id="sec-audit"><section className="order-detail-card"><div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={History} tone="blue" /><h3>Audit history</h3></div></div>{renderAuditTimeline()}</section></div>
        </aside>
      </div>
    </Wrapper>
  );
};
