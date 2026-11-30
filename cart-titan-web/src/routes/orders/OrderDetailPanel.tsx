import { useEffect, useRef, useState, type ReactNode } from "react";
import { customerMessageLabel } from "../../shared/formatting/customerComms";
import type { Eligibility, WorkflowAction } from "../../shared/orders/bulkWorkflow";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  ArrowLeft,
  CheckCircle2,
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
  UserRound,
  Wrench,
  X,
} from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";
import { api, postJson } from "../../shared/api/client";
import type { CustomerComms, OrderDetail, OrderSourceTruth, TimelineEntry } from "../../shared/api/types";
import { dateTime, money, titleCase } from "../../shared/formatting/format";
import { ErrorState, LoadingState } from "../../shared/ui/StateViews";
import { canFinanceLane, hasPermission } from "../../app/access";
import { useAuth } from "../../shared/auth/AuthContext";
import { getPrintBlockReason, getPrintReadiness, openPackingSlipPdf, type PackingSlipFormat } from "../../shared/orders/packingSlips";
import { printManifest } from "../../shared/orders/manifest";
import { CloseableDetails } from "../../shared/ui/CloseableDetails";
import { OptionalDeliveryDetails } from "./OptionalDeliveryDetails";
import { OrderFollowUp } from "./OrderFollowUp";
import { OrderBlockers } from "./OrderBlockers";
import { FreeGoodsApproval } from "./FreeGoodsApproval";
import { ReturnJourney } from "./ReturnJourney";
import { MarkPending, StockResolutionPanel, ResolutionHistoryPanel } from "./StockResolution";
import { Waybill } from "./Waybill";
import { FezBookingStatus } from "./FezBookingStatus";
import { FulfillmentCorrectionNote } from "./FulfillmentCorrectionNote";
import { OrderDetailSection } from "./OrderDetailSection";
import { LogisticsPartnerPill } from "./OrderQueuePills";
import { BulkWorkflow } from "../../shared/orders/BulkWorkflowControls";
import "./order-detail-compact.css";

type Props = {
  orderId: string;
  routeKind: "orders" | "logistics" | "finance";
  onClose: () => void;
  variant?: "drawer" | "page";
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
  refunded_complete: "Historical refund status: the physical order outcome needs review.",
  returned_complete: "Return is complete and the order is no longer actionable.",
  closed: "Historical order outcome needs review. Fulfilment remains on hold.",
};

const statusLabels: Record<string, string> = {
  cancelled_complete: "Cancelled",
  refunded_complete: "Outcome needs review",
  closed: "Outcome needs review",
  outcome_needs_review: "Outcome needs review",
  returned_complete: "Returned",
  pickup_completed: "Pickup completed",
};

const statusLabel = (status: string) => statusLabels[status] || titleCase(status);

const timelineEventLabels: Record<string, string> = {
  returned_parcel_received: "Returned parcel received",
  waybill_recorded: "Waybill saved",
  checkout_fulfillment_corrected: "Fulfillment corrected from checkout",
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
  if (event.event_type === "return_journey_saved" && event.note) {
    try {
      const change = JSON.parse(event.note);
      return `Attempt ${change.expected_attempt}: ${titleCase(change.action)}. ${change.reason || ""}${change.next_attempt ? ` Next attempt: ${change.next_attempt}.` : ""}`;
    } catch { return "Return action recorded. Review the return history."; }
  }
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

const paymentProviderDisplayName = (providerCode?: string | null) => {
  const normalized = String(providerCode || "").toLowerCase();
  if (normalized.includes("paystack")) return "Paystack";
  if (normalized.includes("opay")) return "OPay";
  if (normalized.includes("seerbit")) return "SeerBit";
  if (normalized.includes("manual")) return "Manual review";
  return titleCase(providerCode || "Payment provider");
};

const paymentProviderLogoTone = (providerCode?: string | null) => {
  const normalized = String(providerCode || "").toLowerCase();
  if (normalized.includes("paystack")) return "paystack";
  if (normalized.includes("opay")) return "opay";
  if (normalized.includes("seerbit")) return "seerbit";
  return "manual";
};

const paymentProviderLogoText = (providerCode?: string | null) => {
  const normalized = String(providerCode || "").toLowerCase();
  if (normalized.includes("paystack")) return "PS";
  if (normalized.includes("opay")) return "OP";
  if (normalized.includes("seerbit")) return "SB";
  return "BB";
};

const paymentStatusTone = (value?: string | null) => {
  const normalized = String(value || "").toLowerCase();
  if (["verified", "success", "paid", "settled", "cleared"].includes(normalized)) return "teal";
  if (["mismatch", "failed", "settlement_exception", "missing_reference"].includes(normalized)) return "coral";
  return "amber";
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
  const surulere = pickupLike && /surulere/i.test(`${detail.pickup_location_label || ""} ${detail.route_code} ${detail.route_name || ""}`);
  return [
    { key: "needs_printing", label: "Needs print" },
    { key: "ready_to_pack", label: "Packing" },
    { key: "picked", label: "QC" },
    { key: "ready", label: surulere ? "Ready for transfer" : pickupLike ? "Pickup ready" : "Handover" },
    ...(surulere ? [{ key: "pickup_shipped_to_surulere", label: "Shipped to Surulere" }, { key: "pickup_arrived_at_location", label: "Pickup ready" }] : []),
    ...(!pickupLike ? [{ key: "in_progress", label: "Shipped" }] : []),
    { key: pickupLike ? "pickup_completed" : "delivered", label: pickupLike ? "Collected" : "Delivered" },
  ];
};

const workflowIndex = (detail: OrderDetail, stages: Array<{ key: string; label: string }>) => {
  if (detail.current_status === "delivered" || detail.current_status === "pickup_completed") return stages.length - 1;
  if (detail.current_status === "in_progress") return Math.max(0, stages.findIndex(stage => stage.key === "in_progress"));
  if (detail.current_status === "delivery_exception" || detail.current_status === "finance_review") {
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

const detailSectionIds = new Set(["sec-workflow", "sec-follow-up", "sec-items", "sec-payment", "sec-comms", "sec-feedback", "sec-finance", "sec-customer", "sec-slip", "sec-fulfillment", "sec-audit"]);

function revealDetailSection(root: HTMLElement | null, hash: string) {
  const id = hash.replace(/^#/, "");
  if (!root || !detailSectionIds.has(id)) return null;
  const target = root.querySelector<HTMLElement>(`#${id}`);
  if (!target) return null;
  if (target instanceof HTMLDetailsElement) target.open = true;
  const focusTarget = target instanceof HTMLDetailsElement ? target.querySelector("summary") : target;
  if (focusTarget) {
    if (!(target instanceof HTMLDetailsElement)) focusTarget.tabIndex = -1;
    focusTarget.focus({ preventScroll: true });
  }
  target.scrollIntoView?.({ block: "start", behavior: "smooth" });
  return id;
}

export const OrderDetailPanel = ({ orderId, routeKind, onClose, variant = "drawer" }: Props) => {
  const { user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const root = useRef<HTMLElement>(null);
  const lastRevealed = useRef("");
  const [revealedSection, setRevealedSection] = useState<string | null>(null);
  const [assignmentBusy, setAssignmentBusy] = useState(false);
  const [collecting, setCollecting] = useState(false);
  const [convertingPickup, setConvertingPickup] = useState(false);
  const [manifestError, setManifestError] = useState("");
  const queryClient = useQueryClient();
  const detailQuery = useQuery({
    queryKey: ["orders", orderId, "detail"],
    queryFn: () => api<OrderDetail>(`/orders/${orderId}`),
    refetchInterval: (query) => query.state.data?.notification_handoffs?.some((row) => row.status !== "accepted")
      || ["pending", "sending", "retrying"].includes(query.state.data?.woo_fulfillment_sync?.status || "")
      || ["pending", "sending", "retrying"].includes(query.state.data?.shopify_fulfillment_sync?.status || "") ? 10000 : false,
  });
  const workflowEligibilityQuery = useQuery({
    queryKey: ["workflow-eligibility", orderId, detailQuery.dataUpdatedAt],
    queryFn: () => postJson<{ items: Eligibility[] }>("/workflow/eligibility", { order_operation_ids: [orderId] }),
    enabled: Boolean(detailQuery.data && hasPermission(user, "queue.read")),
  });
  const timelineQuery = useQuery({
    queryKey: ["orders", orderId, "timeline"],
    queryFn: () => api<TimelineEntry[]>(`/orders/${orderId}/timeline`),
  });
  const commsQuery = useQuery({
    queryKey: ["orders", orderId, "customer-comms", detailQuery.data?.notification_handoffs?.map((row) => row.status).join("|")],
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
      setCollecting(false);
      setConvertingPickup(false);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["orders"] }),
        queryClient.invalidateQueries({ queryKey: ["deliveries"] }),
        queryClient.invalidateQueries({ queryKey: ["finance"] }),
        queryClient.invalidateQueries({ queryKey: ["orders", orderId] }),
      ]);
    },
  });
  const printMutation = useMutation({
    mutationFn: async ({ detail, packingSlipFormat = "a4" }: { detail: OrderDetail; packingSlipFormat?: PackingSlipFormat }) => {
      const blockedReason = getPrintBlockReason(detail);
      if (blockedReason) throw new Error(`${detail.external_order_ref} cannot be printed: ${blockedReason}`);
      await openPackingSlipPdf([detail.id], "Single slip printed", packingSlipFormat);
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

  useEffect(() => {
    if (variant !== "page") return;
    const reveal = (hash: string) => {
      if (!detailSectionIds.has(hash.replace(/^#/, ""))) { lastRevealed.current = ""; return; }
      const key = `${orderId}:${hash}`;
      if (key === lastRevealed.current) return;
      const id = revealDetailSection(root.current, hash);
      if (id) { lastRevealed.current = key; setRevealedSection(`${orderId}:${id}`); }
    };
    reveal(location.hash || window.location.hash);
    const onHash = () => reveal(window.location.hash);
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, [orderId, variant, location.hash, detailQuery.dataUpdatedAt]);

  if (detailQuery.isLoading) return <LoadingState label="Loading order detail" />;
  if (detailQuery.isError) return <ErrorState message={detailQuery.error.message} onRetry={() => void detailQuery.refetch()} />;

  const detail = detailQuery.data;
  if (!detail) return null;

  const can = (permission: string) => hasPermission(user, permission);
  const canFinance = can("payment_verification.review") || can("refund.approve");
  const canUseFinanceLane = canFinanceLane(user);
  const postAction = (path: string, payload?: unknown) => actionMutation.mutate({ path, payload: payload && typeof payload === "object" && !Array.isArray(payload) ? { ...payload, expected_attempt: detailQuery.data?.attempt_number } : payload });
  const latestPayment = detail.payment_snapshots?.[0] || null;
  const timeline = timelineQuery.data || [];
  const comms = commsQuery.data;
  const sourceTruth = sourceTruthQuery.data;
  const mappingOptions = mappingOptionsQuery.data?.items || [];
  const isDeliveryOrder = fulfillmentGroup(detail.fulfillment_method_code) === "delivery";
  const isPickupOrder = isStorePickup(detail);
  const printReadiness = getPrintReadiness(detail);
  const printCount = detail.print_batch_ids?.length || 0;
  const printVerb = printReadiness.state === "printed" ? "Reprint" : "Print";
  const caseId = detail.resolutions?.[0]?.id;
  const placedAt = detail.placed_at || orderCreatedAt(detail, timeline);
  const lineSubtotal = detail.lines.reduce((sum, line) => sum + Number(line.line_total_amount || 0), 0);
  const fulfillmentKind = fulfillmentGroup(detail.fulfillment_method_code);
  const destination = fulfillmentDestinationLabel(detail);
  const sourceMismatchReasons = sourceTruth?.status === "available" ? sourceTruth.mismatch_reasons || [] : [];
  const Wrapper = variant === "page" ? "section" : "aside";
  const compact = variant === "page";
  const paymentAmount = latestPayment?.amount_captured != null && latestPayment.amount_captured !== "" ? money(latestPayment.amount_captured) : "Amount not recorded";
  const pendingFinancialEffect = Number(detail.refund_summary?.pending_amount || 0) > 0
    || Number(detail.refund_summary?.additional_payment?.pending_amount || 0) > 0;
  const paymentAttention = detail.payment_state !== "cleared" || !latestPayment || latestPayment.verification_status !== "verified"
    || latestPayment.amount_captured == null || latestPayment.amount_captured === "" || !latestPayment.provider_transaction_ref
    || Boolean(detail.refund_summary?.requires_review) || pendingFinancialEffect;
  const commsAvailable = comms?.status === "available" || comms?.status === "ok";
  const pendingHandoffs = (detail.notification_handoffs || []).filter(row => row.status !== "accepted");
  const commsAttention = !commsAvailable || Boolean(comms?.summary?.failed || comms?.summary?.retryable || comms?.summary?.sending_paused || pendingHandoffs.length);
  const financeAttention = detail.current_status === "finance_review" || Boolean(caseId || detail.refund_summary?.requires_review) || pendingFinancialEffect;
  const fulfillmentAttention = needsDeliveryMapping(detail) || detail.current_status === "delivery_exception" || Boolean(detail.can_receive_return)
    || (detail.provider_order_submissions || []).some(row => Boolean(row.failure_reason) || ["unknown", "blocked", "failed"].includes(row.submission_status))
    || [detail.woo_fulfillment_sync, detail.shopify_fulfillment_sync].some(row => Boolean(row?.last_error) || ["needs_attention", "retrying"].includes(row?.status || ""));
  const feedbackAttention = ["send_failed", "expired"].includes(detail.feedback?.request?.status || "") || Boolean(getFeedbackValue(detail.feedback?.response, "issue_category"));
  const secondaryHeading = (title: string, icon: typeof Activity, tone: DetailIconTone) => compact ? null : <div className="order-detail-title-row"><DetailIcon icon={icon} tone={tone} /><h3>{title}</h3></div>;
  const section = (id: string, title: string, summary: string, attention: boolean, children: ReactNode) => <OrderDetailSection key={`${orderId}:${id}`} id={id} title={title} summary={summary} attention={attention} revealed={revealedSection === `${orderId}:${id}`} compact={compact}>{children}</OrderDetailSection>;


  const workflowActions = [
    detail.assignments?.length && ["ready", "in_progress", "delivery_exception"].includes(detail.current_status) && can("queue.read") ? <button key="manifest" className="dub-button dub-button-outline order-detail-menu-action" type="button" onClick={() => { setManifestError(""); void printManifest([detail.id]).catch(error => setManifestError(error.message)); }}>Manifest: print</button> : null,
    isStorePickup(detail) && detail.current_status === "ready" && /surulere/i.test(`${detail.pickup_location_label || ""} ${detail.route_code} ${detail.route_name || ""}`) && detail.pickup_availability_state === "arrival_pending" && can("handover.record") ? (
      <button key="ship-surulere" className="dub-button dub-button-outline order-detail-menu-action" type="button" disabled={actionMutation.isPending} onClick={() => postAction(`/deliveries/${detail.id}/ship-to-surulere`, { note: "Shipped to Surulere store" })}>Ship to Surulere</button>
    ) : null,
    isStorePickup(detail) && detail.current_status === "ready" && detail.pickup_availability_state === "arrival_pending" && can("handover.record") ? (
      <button key="pickup-arrival" className="dub-button dub-button-outline order-detail-menu-action" type="button" disabled={actionMutation.isPending} onClick={() => postAction(`/deliveries/${detail.id}/pickup-arrival`, { note: "Arrival at pickup location confirmed" })}>Confirm pickup arrival</button>
    ) : null,
    isStorePickup(detail) && detail.current_status === "ready" && detail.pickup_available && can("pickup.collection.record") ? (
      <button key="collect" className="dub-button dub-button-outline order-detail-menu-action" type="button" onClick={() => setCollecting(true)}>Mark as collected</button>
    ) : null,
    detail.fulfillment_method_code === "store_pickup" && detail.current_status === "ready" && !detail.assignments?.length && can("provider.assign") ? (
      <button key="pickup-delivery" className="dub-button dub-button-outline order-detail-menu-action" type="button" onClick={() => setConvertingPickup(true)}>Assign logistics partner</button>
    ) : null,
    ["in_progress", "delivery_exception", "returned", "returned_complete"].includes(detail.current_status) && can("provider_status.update") ? (
      <button key="order-returned" className="dub-button dub-button-outline order-detail-menu-action" type="button" onClick={() => root.current?.querySelector("#sec-return")?.scrollIntoView({ behavior: "smooth", block: "start" })}>Order returned</button>
    ) : null,
    can("print_batch.create") && !getPrintBlockReason(detail) && detail.current_status !== "needs_printing" ? (
      <button key="print-slip" className="dub-button dub-button-outline order-detail-menu-action" type="button" disabled={printMutation.isPending} onClick={() => printMutation.mutate({ detail })}>
        {printVerb} slip
      </button>
    ) : null,
    can("print_batch.create") && !getPrintBlockReason(detail) ? (
      <button
        key="print-continuous"
        className="dub-button dub-button-outline order-detail-menu-action"
        type="button"
        disabled={printMutation.isPending}
        onClick={() => printMutation.mutate({ detail, packingSlipFormat: "thermal_roll" })}
      >
        {printVerb} continuous slip
      </button>
    ) : null,
    can("print_batch.create") && !getPrintBlockReason(detail) ? (
      <button
        key="print-thermal"
        className="dub-button dub-button-outline order-detail-menu-action"
        type="button"
        disabled={printMutation.isPending}
        onClick={() => printMutation.mutate({ detail, packingSlipFormat: "thermal_4x6" })}
      >
        {printVerb} 4x6 label
      </button>
    ) : null,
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
    can("resolution.case.create") && !detail.resolutions?.some(row => row.resolution_type === "stock_exception" && !["closed", "rejected"].includes(row.current_status)) ? (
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
    caseId && canFinance && detail.resolutions.find(row => row.id === caseId)?.resolution_type !== "stock_exception" ? (
      <button key="approve" className="dub-button dub-button-outline order-detail-menu-action" type="button" onClick={() => postAction(`/resolution-cases/${caseId}/approve`, { note: "Approved from Cart Titan", customer_visible_outcome: "Approved" })}>
        Approve case
      </button>
    ) : null,
    caseId && canFinance && detail.resolutions.find(row => row.id === caseId)?.resolution_type !== "stock_exception" ? (
      <button key="refund" className="dub-button dub-button-outline order-detail-menu-action" type="button" onClick={() => postAction(`/resolution-cases/${caseId}/effects`, { effect_type: "refund", effect_status: "succeeded", target_system: "manual_finance", target_reference: latestPayment?.provider_transaction_ref || null, note: "Refund/reversal recorded by finance." })}>
        Record refund
      </button>
    ) : null,
  ].filter(Boolean);

  const actionMenuVisible = workflowActions.length || secondaryActions.length;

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
        </div>
      </CloseableDetails>
    ) : null;

  const renderWorkflowCard = () => {
    const stages = workflowStages(detail);
    const lastTransfer = timeline.find(event => event.event_type === "pickup_transfer_required")?.occurred_at;
    const shipped = timeline.some(event => event.event_type === "pickup_shipped_to_surulere" && (!lastTransfer || event.occurred_at >= lastTransfer));
    const surulereIndex = detail.current_status === "ready" && stages.some(stage => stage.key === "pickup_shipped_to_surulere")
      ? detail.pickup_available ? stages.findIndex(stage => stage.key === "pickup_arrived_at_location") : shipped ? stages.findIndex(stage => stage.key === "pickup_shipped_to_surulere") : -1 : -1;
    const currentIndex = surulereIndex >= 0 ? surulereIndex : workflowIndex(detail, stages);
    const flag = workflowFlag(detail);
    return (
      <section className="order-detail-card">
        <div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={Activity} tone="amber" /><h3>Workflow state</h3></div><MarkPending detail={detail} allowed={can("order.pack.mark")} /></div>
        <div className="order-detail-copy-stack"><strong>{statusLabel(detail.current_status)}</strong><span>{workflowStatusDescriptions[detail.current_status] || "Operational status currently active on this order."}</span></div>
        <div className="ct-rail" aria-label="Order workflow progress">
          {stages.map((stage, index) => {
            const tone = index < currentIndex ? "done" : index === currentIndex ? "current" : "";
            return <div key={stage.key} className={`ct-rail-node ${tone}`}><span className="ct-rail-line" /><span className="ct-rail-dot" /><span className="ct-rail-label">{stage.label}</span></div>;
          })}
        </div>
        {flag ? <div className="ct-rail-flagged">{flag}</div> : null}
        {manifestError ? <p role="alert">{manifestError}</p> : null}
        {shipped && detail.pickup_availability_state === "arrival_pending" ? <div className="ct-detail-note">Shipment to Surulere recorded. Confirm arrival before collection.</div> : null}
        {["returned", "returned_complete"].includes(detail.current_status) ? <div className="ct-detail-note">Order returned · Review the parcel and choose the next step below.</div> : null}
        {(detail.attempt_number || 1) > 1 ? <div className="ct-detail-note">Order returned · {detail.assignments?.length ? "Re-assigned" : "Awaiting reassignment"} · Delivery attempt {detail.attempt_number}. Earlier delivery details remain in the return history.</div> : null}
        {actionMutation.error ? <p role="alert">{actionMutation.error.message}</p> : null}
        {collecting ? <form className="detail-form-grid" onSubmit={event => { event.preventDefault(); const form = new FormData(event.currentTarget); postAction(`/deliveries/${detail.id}/pickup-complete`, { note: `Collected by ${String(form.get("recipient")).trim()} · Recipient accepted this order` }); }}><label>Collected by<input name="recipient" required maxLength={255} /></label><label><input type="checkbox" required /> Recipient accepted this order</label><div className="hero-actions"><button className="dub-button dub-button-primary" type="submit" disabled={actionMutation.isPending}>Confirm collection</button><button className="dub-button dub-button-outline" type="button" onClick={() => setCollecting(false)}>Cancel</button></div></form> : null}
        {convertingPickup ? <form className="detail-form-grid" onSubmit={event => { event.preventDefault(); const form = new FormData(event.currentTarget); postAction(`/deliveries/${detail.id}/pickup-to-delivery`, { address: String(form.get("address") || "").trim(), fee: String(form.get("fee") || ""), customer_confirmed: form.get("confirmed") === "on" }); }}><p>Record the customer's delivery request, then choose a logistics partner. The fee is recorded as unverified; no payment is assumed.</p><label>Delivery address<input name="address" required minLength={3} maxLength={255} /></label><label>Delivery fee ({detail.currency_code})<input name="fee" type="number" min="0" step="0.01" required /></label><label><input type="checkbox" name="confirmed" required /> Customer requested delivery and agreed to the fee</label><div className="hero-actions"><button className="dub-button dub-button-primary" type="submit" disabled={actionMutation.isPending}>Save and choose partner</button><button className="dub-button dub-button-outline" type="button" onClick={() => setConvertingPickup(false)}>Cancel</button></div></form> : null}
        {detail.reconciliation_block_reasons.length > 0 ? <div className="ct-rail-flagged">{detail.reconciliation_block_reasons.map(reason => sourceReconciliationReasonLabels[reason] || titleCase(reason)).join(" ")}</div> : null}
      </section>
    );
  };

  const renderItemsCard = () => (
    <section className="order-detail-card">
      <div className="order-detail-card-head"><div className="order-detail-title-row"><DetailIcon icon={Package} tone="purple" /><h3>Items</h3></div><span className="card-title-count">{detail.lines.length} item{detail.lines.length === 1 ? "" : "s"}</span></div>
      <div className="ct-item-table-wrap">
        <table className="ct-item-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Product</th>
              <th>SKU</th>
              <th>Qty</th>
              <th>Unit price</th>
              <th>Total</th>
            </tr>
          </thead>
          <tbody>
            {detail.lines.map((line, index) => {
              const quantity = Number(line.quantity_ordered || 0);
              const lineTotal = Number(line.line_total_amount || 0);
              const unitPrice = quantity > 0 ? lineTotal / quantity : 0;
              return (
                <tr key={line.id}>
                  <td>{index + 1}</td>
                  <td>
                    <div className="ct-item-product">
                      <div className="ct-item-thumb"><Package size={15} /></div>
                      <div>
                        <div className="ct-item-name">{line.product_name_snapshot || line.sku || line.id || "Item"}</div>
                        {line.variant_name_snapshot ? <div className="ct-item-variant">{line.variant_name_snapshot}</div> : null}
                      </div>
                    </div>
                  </td>
                  <td className="ct-mono">{line.sku || "-"}</td>
                  <td>{line.quantity_ordered}</td>
                  <td>{money(unitPrice)}</td>
                  <td><strong>{money(line.line_total_amount)}</strong></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="ct-order-totals">
        <div className="ct-subtotal-row"><span>Items subtotal</span><strong>{money(lineSubtotal)}</strong></div>
        <div className="ct-subtotal-row"><span>Delivery charge</span><strong>{money(detail.checkout_delivery_charge_amount || 0)}</strong></div>
        <div className="ct-subtotal-row is-grand"><span>Order total</span><strong>{money(detail.order_total_amount)}</strong></div>
      </div>
    </section>
  );

  const renderEvidenceTile = (label: string, value: string | number, className = "") => <article className="ct-evidence-tile"><span className="ct-evidence-key">{label}</span><strong className={className}>{value}</strong></article>;

  const renderPaymentMilestone = (label: string, value: string, state: "done" | "current" | "muted") => (
    <div className={`ct-payment-milestone ct-payment-milestone-${state}`}>
      <span className="ct-payment-step-dot">{state === "done" ? "✓" : ""}</span>
      <div>
        <strong>{label}</strong>
        <span>{value}</span>
      </div>
    </div>
  );

  const renderPaymentEvidenceCard = () => (
    <section className="order-detail-card ct-payment-evidence-card">
      <div className="order-detail-card-head">
        {secondaryHeading("Payment evidence", CreditCard, "amber")}
        {latestPayment ? <span className={`ct-card-state-pill ct-pill-${paymentStatusTone(latestPayment.verification_status)}`}>{titleCase(latestPayment.verification_status || "Not recorded")}</span> : null}
      </div>
      {latestPayment ? (
        <div className="ct-evidence-shell">
          <div className="ct-evidence-hero">
            <div className={`ct-payment-provider-logo ct-payment-provider-logo-${paymentProviderLogoTone(latestPayment.payment_provider_code)}`} aria-label={`${paymentProviderDisplayName(latestPayment.payment_provider_code)} logo`}>
              <span>{paymentProviderLogoText(latestPayment.payment_provider_code)}</span>
            </div>
            <div className="ct-evidence-primary">
              <strong>{paymentProviderDisplayName(latestPayment.payment_provider_code)}</strong>
              <span className="ct-mono">{latestPayment.provider_transaction_ref || "No transaction reference captured"}</span>
            </div>
            <div className="ct-evidence-amount">
              <strong>{paymentAmount}</strong>
              <span>Amount paid</span>
            </div>
          </div>
          <div className="ct-payment-steps" aria-label="Payment verification steps">
            {renderPaymentMilestone("Captured", latestPayment.verified_at ? dateTime(latestPayment.verified_at) : titleCase(latestPayment.payment_status || detail.payment_state || "Paid"), ["success", "paid", "cleared"].includes(String(latestPayment.payment_status || detail.payment_state).toLowerCase()) ? "done" : "current")}
            {renderPaymentMilestone("Verified", latestPayment.verified_at ? dateTime(latestPayment.verified_at) : titleCase(latestPayment.verification_status || "Not recorded"), latestPayment.verification_status === "verified" ? "done" : "current")}
            {renderPaymentMilestone(titleCase(latestPayment.settlement_status || "Settlement not recorded"), latestPayment.settlement_status ? titleCase(latestPayment.settlement_status) : "—", latestPayment.settlement_status === "settled" ? "done" : latestPayment.settlement_status ? "current" : "muted")}
          </div>
        </div>
      ) : <div className="ct-detail-note"><strong>No payment evidence captured yet</strong><span>Use the finance tools in the top-right menu only if Ymir or the payment relay has not yet written the payment truth.</span></div>}
      {detail.refund_summary && detail.refund_summary.status !== "none" ? <div className="ct-detail-note" aria-label="Refund summary"><strong>{detail.refund_summary.label}</strong><span>{money(detail.refund_summary.confirmed_amount)} confirmed · {money(detail.refund_summary.pending_amount)} pending. Refunds are tracked separately from fulfilment.</span></div> : null}
      {detail.refund_summary?.additional_payment && detail.refund_summary.additional_payment.status !== "none" ? <div className="ct-detail-note" aria-label="Additional payment summary"><strong>{detail.refund_summary.additional_payment.label}</strong><span>{money(detail.refund_summary.additional_payment.confirmed_amount)} received · {money(detail.refund_summary.additional_payment.pending_amount)} pending.</span></div> : null}
    </section>
  );

  const renderFulfillmentSummary = () => {
    const destination = isDeliveryOrder ? deliveryAddressLabel(detail) : detail.pickup_location_label || detail.route_name || "";
    const destinationMeta = isDeliveryOrder
      ? [detail.delivery_area_label || detail.delivery_area_code, detail.coverage_code].filter(Boolean).join(" · ")
      : detail.pickup_location_label || "Store pickup";
    return (
      <div className="ct-fulfillment-shell">
        <div className="ct-fulfillment-hero">
          <div className="ct-fulfillment-logo" aria-hidden="true"><MapPin size={20} strokeWidth={2.1} /></div>
          <div className="ct-fulfillment-address">
            <strong>{destination || (isDeliveryOrder ? "No delivery address captured" : "Pickup point not captured")}</strong>
            <span>{destinationMeta || fulfillmentDestinationLabel(detail) || "No route metadata captured"}</span>
          </div>
        </div>
        <div className="ct-fulfillment-facts">
          <div><span>Logistics partner</span><strong>{detail.assignments?.[0]?.provider_name || (detail.assignments?.[0]?.provider_code ? titleCase(detail.assignments[0].provider_code) : "Not assigned")}</strong></div>
          <div><span>Service</span><strong>{fulfillmentOptionLabel(detail) || fulfillmentLabel(detail)}</strong></div>
          <div><span>{isDeliveryOrder ? "Zone code" : "Pickup point"}</span><strong>{isDeliveryOrder ? detail.coverage_code || "No zone code" : detail.pickup_location_label || detail.route_name || "Not captured"}</strong></div>
        </div>
      </div>
    );
  };

  const renderFulfillmentCard = () => (
    <section className="order-detail-card ct-fulfillment-evidence-card">
      <div className="order-detail-card-head">
        {secondaryHeading("Fulfillment", MapPin, "green")}
        <span className="ct-card-state-pill ct-pill-blue">{statusLabel(detail.current_status)}</span>
      </div>
      {renderFulfillmentSummary()}
      {detail.woo_fulfillment_sync ? <div className="ct-detail-note"><strong>Woo status: {detail.woo_fulfillment_sync.status === "updated" ? "Updated" : detail.woo_fulfillment_sync.status === "needs_attention" ? "Needs attention" : "Pending"}</strong><p>{titleCase(detail.woo_fulfillment_sync.target_status)}{detail.woo_fulfillment_sync.last_error ? ` · ${detail.woo_fulfillment_sync.last_error}` : ""}</p>{["needs_attention", "retrying"].includes(detail.woo_fulfillment_sync.status) && (can("provider_status.update") || can("pickup.collection.record")) ? <button type="button" className="dub-button dub-button-outline" disabled={actionMutation.isPending} onClick={() => postAction(`/deliveries/${detail.id}/retry-woo-sync`, {})}>Retry Woo update</button> : null}</div> : null}
      {detail.shopify_fulfillment_sync ? <div className="ct-detail-note"><strong>Shopify status: {detail.shopify_fulfillment_sync.status === "updated" ? "Updated" : detail.shopify_fulfillment_sync.status === "needs_attention" ? "Needs attention" : "Pending"}</strong><p>{detail.shopify_fulfillment_sync.target_status === "completed" ? "Delivered" : "Shipped"}{detail.shopify_fulfillment_sync.last_error ? ` · ${detail.shopify_fulfillment_sync.last_error}` : ""}</p>{["needs_attention", "retrying"].includes(detail.shopify_fulfillment_sync.status) && (can("provider_status.update") || can("pickup.collection.record")) ? <button type="button" className="dub-button dub-button-outline" disabled={actionMutation.isPending} onClick={() => postAction(`/deliveries/${detail.id}/retry-shopify-sync`, {})}>Retry Shopify update</button> : null}</div> : null}
      {isDeliveryOrder ? <OptionalDeliveryDetails key={`delivery-details:${detail.id}`} orderId={detail.id} canCapture={can("proof.capture")} /> : null}
      <Waybill key={detail.id} orderId={detail.id} assignment={detail.assignments?.[0]} canEdit={can("provider.assign") || can("provider_status.update")} />
      <FezBookingStatus reconcile={can("provider.assign") && routeKind === "logistics" ? (reference, note) => postAction(`/deliveries/${detail.id}/fez-locker/reconcile`, { provider_reference: reference, note }) : undefined} detail={detail} refresh={() => { void detailQuery.refetch(); }} submit={can("provider.assign") && routeKind === "logistics" ? () => postAction(`/deliveries/${detail.id}/fez-locker/submit`, { note: "Manual FEZ booking requested from order detail" }) : undefined} busy={actionMutation.isPending || detailQuery.isFetching} />
    </section>
  );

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
      <section className="order-detail-card ct-source-truth-card">
        <details open={Boolean(mismatchReasons.length)}>
          <summary>
            <div className="order-detail-title-row"><DetailIcon icon={Route} tone="blue" /><h3>Source truth</h3></div>
            {mismatchReasons.length ? <span className="order-feedback-status coral">Mismatch</span> : <span className="order-feedback-status teal">Matched</span>}
          </summary>
          <div className="ct-source-truth-body">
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
          </div>
        </details>
      </section>
    );
  };

  const renderCustomerCommsSection = () => {
    const pending = (detail.notification_handoffs || []).filter((row) => row.status !== "accepted");
    const handoffNotice = pending.length ? <div className="ct-detail-note" role="status"><strong>Saved; notification processing is pending</strong><span>Your order action is saved. {pending.some((row) => row.status === "retrying") ? "The notification handoff is being retried automatically." : "The notification request is waiting to be handed over."} You do not need to repeat the order action.</span></div> : null;
    if (!comms) {
      return <section className="order-detail-card"><div className="order-detail-card-head">{secondaryHeading("Customer comms", Mail, "blue")}</div>{handoffNotice}<div className="ct-detail-note"><strong>Loading customer comms</strong><span>Checking Ymir for live customer-facing email history on this order.</span></div></section>;
    }
    const isAvailable = comms.status === "available" || comms.status === "ok";
    const summary = isAvailable ? comms.summary || commsFallback(detail).summary : null;
    const latestItem = isAvailable ? comms.items?.[0] || null : null;
    const stats = isAvailable ? { sent: summary?.delivered ?? "Not reported", retryable: summary?.retryable || summary?.failed || 0, inFlight: (summary?.pending || 0) + (summary?.processing || 0), latestStatus: latestItem ? customerMessageLabel(latestItem) : "No activity" } : { sent: "Unavailable", retryable: "Unavailable", inFlight: "Unavailable", latestStatus: "Bridge unavailable" };
    return (
      <section className="order-detail-card">
        <div className="order-detail-card-head">{secondaryHeading("Customer comms", Mail, "blue")}<button className="dub-button dub-button-outline compact-btn" type="button" onClick={() => navigate(`/customer-comms?order=${detail.id}`)}>Open message page</button></div>
        <div className="ct-comms-stats"><div className="ct-comms-stat"><b>{stats.sent}</b>Delivered</div><div className="ct-comms-stat"><b>{stats.retryable}</b>Needs retry</div><div className="ct-comms-stat"><b>{stats.inFlight}</b>In flight</div><div className="ct-comms-stat"><b>{stats.latestStatus}</b>Latest status</div></div>
        {handoffNotice}
        {summary?.sending_paused ? <div className="ct-detail-note" role="status"><strong>Automated customer sending is paused</strong><span>Messages remain queued while email delivery is repaired.</span></div> : null}
        {comms.source_ref ? <p className="muted order-detail-footnote"><span className="ct-mono">Ymir source ref: {comms.source_ref}</span></p> : null}
        {!isAvailable ? <div className="ct-detail-note"><strong>Unavailable right now</strong><span>{comms.unavailable_reason || "Customer comms are temporarily unavailable from Ymir."}</span></div> : !comms.items?.length ? <div className="ct-detail-note"><strong>No emails recorded yet</strong><span>Ymir has no persisted email notifications for this order at the moment.</span></div> : latestItem ? (
          <>
            <article className="ct-email-card"><div className="ct-email-top"><span>{latestItem.event_label || titleCase(latestItem.event_type)}</span><span>{customerMessageLabel(latestItem)}</span></div><div className="muted">{latestItem.subject || "No subject captured"}</div><div className="muted">{latestItem.recipient_email || comms.customer_email || "No recipient email"}</div></article>
            <div className="ct-detail-rows"><div className="ct-detail-row"><span>Attempts</span><strong>{latestItem.attempt_count} / {latestItem.max_attempts}</strong></div><div className="ct-detail-row"><span>Last attempt</span><strong>{dateTime(latestItem.last_attempted_at || latestItem.created_at)}</strong></div>{latestItem.status === "pending" && !summary?.sending_paused && latestItem.delivery_status !== "held" && latestItem.next_attempt_at ? <div className="ct-detail-row"><span>Next automatic retry</span><strong>{dateTime(latestItem.next_attempt_at)}</strong></div> : null}</div>
            {latestItem.delivery_reason ? <div className="ct-detail-note"><strong>Delivery update</strong><span>{latestItem.delivery_reason}{latestItem.delivery_at ? ` · ${dateTime(latestItem.delivery_at)}` : ""}</span></div> : null}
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
      return <section className="order-detail-card"><div className="order-detail-card-head">{secondaryHeading("Order feedback", MessageSquare, "blue")}<button className="dub-button dub-button-outline compact-btn" type="button" disabled={feedbackMutation.isPending} onClick={() => feedbackMutation.mutate()}>Create link</button></div><div className="ct-detail-note"><strong>No order feedback link yet</strong><span>Create one manually, or let Cart Titan request it automatically after delivery or pickup completion.</span></div></section>;
    }
    const statusTone = request.status === "submitted" ? "teal" : request.status === "expired" || request.status === "send_failed" ? "coral" : "";
    return (
      <section className="order-detail-card">
        <div className="order-detail-card-head">{secondaryHeading("Order feedback", MessageSquare, "blue")}<span className={`order-feedback-status ${statusTone}`}>{titleCase(request.status)}</span></div>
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
    return <section className="order-detail-card"><div className="order-detail-card-head">{secondaryHeading("Finance review", ShieldCheck, "orange")}</div><div className="order-detail-copy-stack"><strong>{laneState}</strong><span>{financeRefundReadinessCopy(detail)}</span></div><p className="ct-finance-note">{actionHint}</p>{caseId ? <div className="ct-detail-note"><strong>Open finance case</strong><span>This order already has a finance-relevant case open and is visible only to finance and admin roles.</span></div> : null}</section>;
  };

  const renderSlipWorkspace = () => {
    if (!can("print_batch.create")) return null;
    const latestPrintEvent = latestSlipPrintEvent(timeline);
    return <section className="order-detail-card"><div className="order-detail-card-head">{secondaryHeading("Packing slip", FileText, "blue")}</div><div className="ct-detail-rows"><div className={`ct-detail-row ct-detail-row-print-${printReadiness.state}`}><span>Slip status</span><strong>{printReadiness.state === "printed" ? `Printed ${printCount} time${printCount === 1 ? "" : "s"}` : printReadiness.label}</strong></div><div className="ct-detail-row"><span>Last print</span><strong>{latestPrintEvent ? dateTime(timelineOccurredAt(latestPrintEvent)) : printReadiness.state === "blocked" ? "Printing is blocked until the issue below is resolved." : "Use the top-right actions menu to print the first slip."}</strong></div></div>{printReadiness.reason ? <div className="ct-detail-note ct-detail-note-print-blocked"><strong>Printing blocked</strong><span>{printReadiness.reason}</span></div> : null}</section>;
  };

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

  const renderCustomerCard = () => {
    const customerEmail = comms?.customer_email || (detail.customer_ref && detail.customer_ref.includes("@") ? detail.customer_ref : "");
    const customerReference = detail.customer_ref && detail.customer_ref !== customerEmail ? detail.customer_ref : "";
    const customerAddress = deliveryAddressLabel(detail) || destination || "No delivery address captured";
    return (
      <section className="order-detail-card ct-customer-card">
        <div className="order-detail-card-head">
          <div className="order-detail-title-row"><DetailIcon icon={UserRound} tone="purple" /><h3>Customer</h3></div>
          <button className="dub-button dub-button-outline compact-btn" type="button" onClick={() => navigate(`/customer-comms?order=${detail.id}`)}>View customer</button>
        </div>
        <div className="ct-customer-profile">
          <div className="ct-customer-avatar" aria-hidden="true">{detail.customer_name_snapshot.trim().slice(0, 2).toUpperCase() || "CU"}</div>
          <div>
            <strong>{detail.customer_name_snapshot || "Customer not captured"}</strong>
            <span>{customerEmail || customerReference || "No customer contact captured"}</span>
          </div>
        </div>
        <div className="ct-customer-contact-grid">
          <div><Mail size={14} /><span>{customerEmail || "No email captured"}</span></div>
          <div><MapPin size={14} /><span>{customerAddress}</span></div>
          {customerReference ? <div><UserRound size={14} /><span>{customerReference}</span></div> : null}
        </div>
      </section>
    );
  };

  const latestAssignment = detail.assignments?.[0] || null;
  const workflowBlock = (action: WorkflowAction) => {
    if (workflowEligibilityQuery.isFetching) return "Checking current eligibility…";
    if (workflowEligibilityQuery.error) return "Could not check eligibility. Refresh before continuing.";
    const actions = workflowEligibilityQuery.data?.items[0]?.actions;
    if (!actions || !Object.hasOwn(actions, action)) return "This action is not permitted.";
    return actions[action] || undefined;
  };
  const primaryOrderAction = (() => {
    if (detail.current_status === "needs_printing" && can("print_batch.create")) {
      return {
        label: printReadiness.state === "blocked" ? "Printing blocked" : `${printVerb} slip`,
        title: printReadiness.reason || undefined,
        disabled: printMutation.isPending || printReadiness.state === "blocked",
        icon: Printer,
        onClick: () => printMutation.mutate({ detail }),
      };
    }
    if (detail.current_status === "ready_to_pack" && can("order.pack.mark")) {
      return {
        label: "Mark as picked",
        title: workflowBlock("picked"),
        disabled: actionMutation.isPending || Boolean(workflowBlock("picked")),
        icon: Package,
        onClick: () => postAction(`/orders/${detail.id}/mark-picked`, { note: "Packed by picker and sent for QC" }),
      };
    }
    if (detail.current_status === "picked" && can("qc.perform")) {
      return {
        label: "Mark as QC",
        title: workflowBlock("ready"),
        disabled: actionMutation.isPending || Boolean(workflowBlock("ready")),
        icon: ShieldCheck,
        onClick: () => postAction(`/orders/${detail.id}/mark-ready`, { qc_note: "QC passed" }),
      };
    }
    if (detail.current_status === "ready" && isDeliveryOrder && can("provider.assign")
      && !latestAssignment) {
      return null;
    }
    if (detail.current_status === "ready" && isDeliveryOrder && can("handover.record")) {
      return {
        label: "Mark as handed over",
        title: workflowBlock("handover") || (latestAssignment ? undefined : "Assign a provider from the Logistics queue before handover."),
        disabled: actionMutation.isPending || !latestAssignment || Boolean(workflowBlock("handover")),
        icon: Truck,
        onClick: () => postAction(`/deliveries/${detail.id}/handover`, {
          handover_mode: "provider_dispatch",
          handover_party_type: "provider",
          handover_party_ref: latestAssignment?.provider_code || null,
          note: "Provider handover recorded from order detail",
        }),
      };
    }
    if (detail.current_status === "in_progress" && isDeliveryOrder && can("provider_status.update")) {
      return {
        label: "Mark as delivered",
        title: workflowBlock("delivered") || (latestAssignment ? undefined : "Assign a provider before marking delivery complete."),
        disabled: actionMutation.isPending || !latestAssignment || Boolean(workflowBlock("delivered")),
        icon: CheckCircle2,
        onClick: () => latestAssignment ? postAction(`/deliveries/${detail.id}/status-updates`, {
          provider_code: latestAssignment.provider_code,
          provider_assignment_id: latestAssignment.id,
          update_source_type: "internal_manual",
          provider_status_code: "delivered",
          mapped_internal_status: "delivered",
          submitted_by_ref: user?.email || null,
          submitted_by_display: user?.name || null,
          status_note: "Marked delivered from order detail.",
          actual_delivery_cost_amount: null,
        }) : undefined,
      };
    }
    return null;
  })();

  const renderAuditTimeline = () => {
    if (timelineQuery.isLoading) return <p className="muted">Loading audit history…</p>;
    if (timelineQuery.isError) return <ErrorState message={timelineQuery.error.message} onRetry={() => void timelineQuery.refetch()} />;
    if (!timeline.length) return <p className="muted">No audit history yet.</p>;
    const sourceReconciliationResolved =
      !detail.reconciliation_block_reasons.length && timeline.some((event) => event.event_type === "source_reconciliation_resolved");
    return <div className="ct-audit-list">{timeline.map((event, index) => {
      const note = timelineNote(event, { sourceReconciliationResolved });
      return <article className="ct-audit-item" key={`${event.event_type}-${event.occurred_at}-${index}`}><span className="ct-audit-dot" /><div><div className="ct-audit-label">{timelineEventLabels[event.event_type] || titleCase(event.event_type)}</div><div className="ct-audit-meta">{timelineActor(event)} · {dateTime(timelineOccurredAt(event))}{event.from_status && event.to_status ? <> · <span className="audit-transition">{titleCase(event.from_status)} → {titleCase(event.to_status)}</span></> : null}</div>{note ? event.event_type === "checkout_fulfillment_corrected" ? <FulfillmentCorrectionNote note={note} /> : <p className="audit-note">{note}</p> : null}</div></article>;
    })}</div>;
  };

  return (
    <Wrapper ref={root} className={variant === "page" ? "ct-order-detail-page" : "drawer drawer-enter ct-order-drawer"} data-route-detail={routeKind}>
      {variant === "page" ? <div className="ct-order-detail-topbar"><button className="ct-back-link" type="button" onClick={onClose}><ArrowLeft size={15} />Back to {routeKind === "logistics" ? "logistics" : routeKind === "finance" ? "finance review" : "orders"}</button><div className="ct-detail-crumb">Order / <b>{detail.external_order_ref}</b></div></div> : null}
      <div className="ct-id-band">
        <div className="ct-id-top">
          <div className="ct-chip-strip"><span className="ct-chip ct-chip-muted">{detail.external_order_ref}</span><span className="ct-chip ct-chip-status">{statusLabel(detail.current_status)}</span><span className={`ct-chip ct-chip-${fulfillmentKind}`}>{fulfillmentLabel(detail)}</span>{isDeliveryOrder || detail.fulfillment_method_code === "provider_pickup" ? <LogisticsPartnerPill label={`Partner: ${latestAssignment?.provider_name || (latestAssignment?.provider_code ? titleCase(latestAssignment.provider_code) : "Not assigned")}`} code={latestAssignment?.provider_code} /> : null}</div>
          <div className="ct-id-actions">
            {detail.current_status === "ready" && isDeliveryOrder && can("provider.assign") ? <BulkWorkflow assignmentOnly kind="logistics"
              rows={latestAssignment ? [] : [{ id: detail.id, external_order_ref: detail.external_order_ref, current_status: detail.current_status, customer_name: detail.customer_name_snapshot, delivery_area_label: fulfillmentDestinationLabel(detail), fulfillment_label: fulfillmentLabel(detail), payment_state: detail.payment_state }]}
              disabled={actionMutation.isPending} revision={detailQuery.dataUpdatedAt} onBusy={setAssignmentBusy} /> : null}
            {primaryOrderAction ? <button className={`dub-button dub-button-primary compact-btn ct-id-primary-action ${primaryOrderAction.label === "Printing blocked" ? "ct-id-print-btn-blocked" : ""}`} disabled={primaryOrderAction.disabled || assignmentBusy} title={primaryOrderAction.title} onClick={primaryOrderAction.onClick}><primaryOrderAction.icon size={14} />{primaryOrderAction.label}</button> : null}
            {renderActionMenu()}
            <button className="icon-btn" type="button" onClick={onClose} aria-label="Close order detail"><X size={15} /></button>
          </div>
        </div>
        <div className="ct-id-title-row">
          <div className="ct-id-order-title">#{detail.external_order_ref}</div>
          <button className="icon-btn order-detail-copy-btn ct-id-title-copy-btn" type="button" onClick={() => navigator.clipboard?.writeText(detail.id)} aria-label="Copy Cart Titan ID"><Copy size={13} /></button>
        </div>
        <div className="ct-id-customer">{detail.customer_name_snapshot}</div>
        <div className="ct-id-meta">
          <span><b>Total</b>{money(detail.order_total_amount)}</span>
          <span><b>Placed</b>{dateTime(placedAt)}</span>
          <span><b>Channel</b>{titleCase(detail.channel_code)}</span>
          {destination ? <span><b>{fulfillmentKind === "delivery" ? "Destination" : "Pickup point"}</b>{destination}</span> : null}
          {detail.odoo_sale_order_ref ? <span><b>Odoo sale</b>{detail.odoo_sale_order_ref}</span> : null}
          <span className="ct-id-meta-long"><b>Cart Titan ID</b><span className="ct-mono">{detail.id}</span></span>
        </div>
      </div>
      {variant === "page" ? <nav className="ct-order-detail-tabs" aria-label="Order detail sections" onClick={event => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        const link = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>("a") : null;
        const id = link ? revealDetailSection(root.current, link.hash) : null;
        if (id) { lastRevealed.current = `${orderId}:${link?.hash}`; setRevealedSection(`${orderId}:${id}`); }
      }}><a className="is-active" href="#sec-workflow"><Activity size={14} />Workflow</a><a href="#sec-items"><Package size={14} />Items</a><a href="#sec-payment"><CreditCard size={14} />Payment</a><a href="#sec-comms"><Mail size={14} />Customer comms</a><a href="#sec-feedback"><MessageSquare size={14} />Feedback</a><a href="#sec-finance"><ShieldCheck size={14} />Finance review</a><a href="#sec-customer"><UserRound size={14} />Customer</a><a href="#sec-slip"><FileText size={14} />Packing slip</a><a href="#sec-fulfillment"><MapPin size={14} />Fulfillment</a><a href="#sec-audit"><History size={14} />Audit history</a></nav> : null}
      <div className={variant === "page" ? "ct-order-detail-page-body" : "ct-order-drawer-scroll"}>
        <main className="ct-order-detail-main">
          <div id="sec-workflow">{renderWorkflowCard()}<OrderBlockers orderId={orderId} version={detailQuery.dataUpdatedAt} source={sourceTruth} /><OrderFollowUp key={`follow-up:${detail.id}`} orderId={orderId} /><ReturnJourney key={`return:${detail.id}`} orderId={detail.id} status={detail.current_status} /><FreeGoodsApproval detail={detail} canApprove={can("zero_value_exception.approve")} busy={actionMutation.isPending} approve={(reason_code, note) => postAction(`/orders/${detail.id}/zero-value-exception/approve`, { reason_code, note })} /></div>
          <StockResolutionPanel detail={detail} canRecover={can("stock_resolution.recover")} canDecide={can("stock_resolution.decide")} canApprove={can("refund.approve")} />
          {(sourceMismatchReasons.length > 0 || detail.reconciliation_block_reasons.length > 0) ? renderSourceTruthSection() : null}
          <div id="sec-items">{renderItemsCard()}</div>
          {section("sec-payment", "Payment evidence", latestPayment ? `${paymentProviderDisplayName(latestPayment.payment_provider_code)} · ${paymentAmount} · ${titleCase(latestPayment.verification_status || "Verification not recorded")} · ${latestPayment.settlement_status ? `Settlement: ${titleCase(latestPayment.settlement_status)}` : "Settlement not recorded"}` : "No payment evidence captured", paymentAttention, renderPaymentEvidenceCard())}
          {section("sec-comms", "Customer comms", !comms ? "Loading message history" : !commsAvailable ? "Message history unavailable" : `${comms.summary.total_notifications} recorded · ${comms.summary.retryable || comms.summary.failed || 0} need retry${pendingHandoffs.length ? ` · ${pendingHandoffs.length} notification handoffs pending` : ""}`, commsAttention, renderCustomerCommsSection())}
          {renderMappingRepair()}
          {section("sec-feedback", "Order feedback", detail.feedback?.request ? `${titleCase(detail.feedback.request.status || "Status not recorded")} · ${detail.feedback.media?.length || 0} attachments` : "No feedback link yet", feedbackAttention, renderOrderFeedbackSection())}
          {section("sec-finance", "Finance review", detail.current_status === "finance_review" ? "Finance is holding this order" : caseId ? `${detail.resolutions.length} recorded cases · Review financial effects` : pendingFinancialEffect ? "Refund or additional payment awaits confirmation" : "No active Finance hold", financeAttention, renderFinanceWorkspace())}
          <ResolutionHistoryPanel detail={detail} compact />
        </main>
        <aside className="ct-order-detail-side">
          <div id="sec-customer">{renderCustomerCard()}</div>
          {section("sec-slip", "Packing slip", printCount ? `Printed ${printCount} time${printCount === 1 ? "" : "s"}` : printReadiness.label, printReadiness.state === "blocked", renderSlipWorkspace())}
          {renderPickupProofCard()}
          {section("sec-fulfillment", "Fulfillment", `${fulfillmentLabel(detail)} · ${destination || "Destination not captured"} · ${detail.assignments[0]?.provider_name || detail.assignments[0]?.provider_code || "Provider not assigned"}`, fulfillmentAttention, renderFulfillmentCard())}
          {section("sec-audit", "Audit history", timelineQuery.isLoading ? "Loading audit history" : timelineQuery.isError ? "Audit history unavailable" : timeline.length ? `${timeline.length} events · Latest: ${timelineEventLabels[timeline[0].event_type] || titleCase(timeline[0].event_type)}` : "No audit events recorded", timelineQuery.isError, <section className="order-detail-card"><div className="order-detail-card-head">{secondaryHeading("Audit history", History, "blue")}</div>{renderAuditTimeline()}{!sourceMismatchReasons.length && !detail.reconciliation_block_reasons.length ? renderSourceTruthSection() : null}</section>)}
        </aside>
      </div>
    </Wrapper>
  );
};
