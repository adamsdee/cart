import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, postJson } from "../../shared/api/client";
import type { Assignment, CustomerComms, OrderDetail, TimelineEntry } from "../../shared/api/types";
import { money, dateTime, titleCase } from "../../shared/formatting/format";
import { ErrorState, LoadingState } from "../../shared/ui/StateViews";
import { hasPermission } from "../../app/access";
import { useAuth } from "../../shared/auth/AuthContext";
import { getPrintBlockReason, getPrintReadiness, openPackingSlipPdf } from "../../shared/orders/packingSlips";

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

export const OrderDetailPanel = ({ orderId, routeKind, onClose, variant = "drawer" }: Props) => {
  const { user } = useAuth();
  const queryClient = useQueryClient();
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
      if (response.public_url && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(response.public_url);
      }
    },
  });

  if (detailQuery.isLoading) return <LoadingState label="Loading order detail" />;
  if (detailQuery.isError) return <ErrorState message={detailQuery.error.message} onRetry={() => void detailQuery.refetch()} />;

  const detail = detailQuery.data;
  if (!detail) return null;

  const latestAssignment = detail.assignments[0];
  const printReadiness = getPrintReadiness(detail);
  const can = (permission: string) => hasPermission(user, permission);
  const postAction = (path: string, payload?: unknown) => actionMutation.mutate({ path, payload });
  const assignmentOptions = assignmentOptionsQuery.data?.items || [];
  const mappingOptions = mappingOptionsQuery.data?.items || [];
  const hasDeliveryAssignment = Boolean(latestAssignment);
  const isDeliveryOrder = fulfillmentGroup(detail.fulfillment_method_code) === "delivery";
  const isPickupOrder = isStorePickup(detail);
  const canSendPickupNotification = isPickupOrder && can("pickup.notification.send") && detail.current_status === "ready";
  const canCompletePickup = isPickupOrder && can("pickup.collection.record") && ["ready", "in_progress"].includes(detail.current_status);
  const placedAt = detail.placed_at || detail.created_at;
  const fulfillmentKind = fulfillmentGroup(detail.fulfillment_method_code);
  const destination = detail.destination_label || detail.delivery_area_label || detail.delivery_address_label || detail.pickup_location_label;

  const Wrapper = variant === "page" ? "section" : "aside";

  return (
    <Wrapper className={variant === "page" ? "ct-order-detail-page" : "drawer drawer-enter ct-order-drawer"} data-route-detail={routeKind}>
      {variant === "page" ? (
        <div className="ct-order-detail-topbar">
          <button className="ct-back-link" type="button" onClick={onClose}>
            <span aria-hidden="true">‹</span>
            Back to {routeKind === "logistics" ? "logistics" : routeKind === "finance" ? "finance review" : "orders"}
          </button>
          <div className="ct-detail-crumb">Orders / <b>{detail.external_order_ref}</b></div>
        </div>
      ) : null}
      <div className="ct-id-band">
        <div className="ct-id-top">
          <div className="ct-chip-strip">
            <span className="ct-chip ct-chip-muted">{detail.external_order_ref}</span>
            <span className="ct-chip ct-chip-status">{titleCase(detail.current_status)}</span>
            <span className={`ct-chip ct-chip-${fulfillmentKind}`}>{detail.fulfillment_option_label || detail.fulfillment_label || titleCase(detail.route_code)}</span>
          </div>
          <div className="ct-id-actions">
            {can("print_batch.create") ? (
              <button className={`dub-button dub-button-outline compact-btn ct-id-print-btn ${printReadiness.state === "blocked" ? "ct-id-print-btn-blocked" : ""}`} disabled={printMutation.isPending || printReadiness.state === "blocked"} onClick={() => printMutation.mutate(detail)}>
                {printReadiness.state === "blocked" ? "Printing blocked" : detail.print_batch_ids?.length ? "Reprint slip" : "Print slip"}
              </button>
            ) : null}
            <button className="icon-btn" type="button" onClick={onClose} aria-label="Close order detail">×</button>
          </div>
        </div>
        <h1 className="ct-id-customer">{detail.customer_name_snapshot}</h1>
        <div className="ct-id-meta">
          <span><b>Total</b> {money(detail.order_total_amount)}</span>
          {placedAt ? <span><b>Placed</b> {dateTime(placedAt)}</span> : null}
          <span><b>Channel</b> {titleCase(detail.channel_code)}</span>
          {destination ? <span><b>{fulfillmentKind === "delivery" ? "Destination" : "Pickup point"}</b> {destination}</span> : null}
          {detail.odoo_sale_order_ref ? <span><b>Odoo sale</b> {detail.odoo_sale_order_ref}</span> : null}
          <span><b>Cart Titan ID</b> <span className="ct-mono">{detail.id}</span></span>
          <button className="icon-btn order-detail-copy-btn" type="button" onClick={() => navigator.clipboard?.writeText(detail.id)} aria-label="Copy Cart Titan ID">⧉</button>
        </div>
      </div>
      {variant === "page" ? (
        <nav className="ct-order-detail-tabs" aria-label="Order detail sections">
          <a href="#sec-workflow">Workflow</a>
          <a href="#sec-items">Items</a>
          <a href="#sec-payment">Payment</a>
          <a href="#sec-comms">Customer comms</a>
          <a href="#sec-finance">Finance review</a>
          <a href="#sec-resolution">Resolution cases</a>
          <a href="#sec-feedback">Feedback</a>
          <a href="#sec-audit">Audit history</a>
        </nav>
      ) : null}
      <div className={variant === "page" ? "ct-order-detail-page-body" : "ct-order-drawer-scroll"}>
        <main className="ct-order-detail-main">

      {actionMutation.isError ? <p className="form-error">{actionMutation.error.message}</p> : null}
      {printMutation.isError ? <p className="form-error">{printMutation.error.message}</p> : null}
      {replayMutation.isError ? <p className="form-error">{replayMutation.error.message}</p> : null}
      {feedbackMutation.isError ? <p className="form-error">{feedbackMutation.error.message}</p> : null}

      <section id="sec-workflow" className="order-detail-card">
        <h3>Operational state</h3>
        <div className="settings-pills">
          <span className="status-chip">{titleCase(detail.current_status)}</span>
          <span className="status-chip">{titleCase(detail.payment_state)}</span>
          <span className="status-chip">{detail.fulfillment_option_label || detail.fulfillment_label || titleCase(detail.route_code)}</span>
          {printReadiness.state !== "neutral" ? <span className={`print-readiness-pill print-readiness-${printReadiness.state}`}>{printReadiness.label}</span> : null}
        </div>
        {printReadiness.reason ? <p className="muted">{printReadiness.reason}</p> : null}
        <dl className="detail-grid">
          <div><dt>Total</dt><dd>{money(detail.order_total_amount)}</dd></div>
          <div><dt>Delivery charge</dt><dd>{money(detail.checkout_delivery_charge_amount)}</dd></div>
          <div><dt>Odoo SO</dt><dd>{detail.odoo_sale_order_ref || "-"}</dd></div>
          <div><dt>Destination</dt><dd>{detail.destination_label || detail.delivery_address_label || "-"}</dd></div>
        </dl>
      </section>

      <section className="order-detail-card">
        <h3>Actions</h3>
        <div className="action-row">
          {can("order.pack.mark") ? <button className="dub-button dub-button-outline" onClick={() => postAction(`/orders/${detail.id}/mark-picked`, { note: "Packed by picker and sent for QC" })}>Mark picked</button> : null}
          {can("qc.perform") ? <button className="dub-button dub-button-outline" onClick={() => postAction(`/orders/${detail.id}/mark-ready`, { qc_note: "QC passed" })}>QC passed</button> : null}
          {can("qc.perform") ? <button className="dub-button dub-button-outline" onClick={() => postAction(`/orders/${detail.id}/return-for-rework`, { qc_note: "Returned for packing correction" })}>Return for rework</button> : null}
          {can("payment_verification.review") || can("exception.manage") ? <button className="dub-button dub-button-outline" onClick={() => postAction(`/orders/${detail.id}/send-to-finance-review`, { note: "Flagged for finance-side review from Cart Titan." })}>Finance review</button> : null}
          {can("resolution.case.create") ? <button className="dub-button dub-button-outline" onClick={() => postAction(`/orders/${detail.id}/resolution-cases`, { resolution_type: "cancellation", request_source: "customer_contact", request_channel: "operator", request_reason_code: "customer_request", request_reason_note: "Opened from order detail.", financial_effect_mode: "refund_required" })}>Open cancellation</button> : null}
        </div>
      </section>

      {isDeliveryOrder && (can("provider.assign") || can("handover.record") || can("provider_status.update")) ? (
        <section className="order-detail-card">
          <h3>Delivery execution</h3>
          {latestAssignment ? (
            <dl className="detail-grid">
              <div><dt>Provider</dt><dd>{latestAssignment.provider_name || latestAssignment.provider_code.toUpperCase()}</dd></div>
              <div><dt>Mode</dt><dd>{providerModeLabel(latestAssignment)}</dd></div>
              <div><dt>Status</dt><dd>{titleCase(latestAssignment.assignment_status)}</dd></div>
              <div><dt>Reference</dt><dd>{latestAssignment.provider_reference || "-"}</dd></div>
            </dl>
          ) : null}
          {can("provider.assign") && !hasDeliveryAssignment ? (
            <form className="detail-form-grid" onSubmit={(event) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              const providerCode = String(form.get("provider_code") || "");
              const selectedProvider = assignmentOptions.find((option) => option.provider_code === providerCode);
              if (!selectedProvider) return;
              postAction(`/deliveries/${detail.id}/assign-provider`, {
                provider_code: selectedProvider.provider_code,
                provider_mode: selectedProvider.provider_mode,
                estimated_delivery_cost_amount: String(form.get("estimated_delivery_cost_amount") || "") || null,
                note: String(form.get("note") || "") || null,
              });
            }}>
              <label>Provider<select name="provider_code" required>
                <option value="">Select eligible provider</option>
                {assignmentOptions.map((option) => (
                  <option key={option.provider_code} value={option.provider_code}>
                    {option.provider_name || option.provider_code.toUpperCase()} · {providerModeLabel(option)}
                  </option>
                ))}
              </select></label>
              <label>Estimated cost<input name="estimated_delivery_cost_amount" type="number" min="0" step="0.01" placeholder="0.00" /></label>
              <label className="settings-form-span">Note<textarea name="note" rows={3} placeholder="Assignment note" /></label>
              <button className="dub-button dub-button-outline" type="submit" disabled={actionMutation.isPending || !assignmentOptions.length}>Assign provider</button>
              {!assignmentOptions.length ? <p className="muted settings-form-span">No eligible delivery providers returned for this order.</p> : null}
            </form>
          ) : null}
          {can("handover.record") && latestAssignment ? (
            <form className="detail-form-grid" onSubmit={(event) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              postAction(`/deliveries/${detail.id}/handover`, {
                handover_mode: "provider_dispatch",
                handover_party_type: "provider",
                handover_party_ref: String(form.get("handover_party_ref") || latestAssignment.provider_code),
                note: String(form.get("note") || "") || null,
              });
            }}>
              <label>Handover party<input name="handover_party_ref" defaultValue={latestAssignment.provider_name || latestAssignment.provider_code.toUpperCase()} /></label>
              <label className="settings-form-span">Note<textarea name="note" rows={3} placeholder="Handover note" /></label>
              <button className="dub-button dub-button-outline" type="submit" disabled={actionMutation.isPending}>Record handover</button>
            </form>
          ) : null}
          {can("provider_status.update") && latestAssignment && ["in_progress", "delivery_exception"].includes(detail.current_status) ? (
            <form className="detail-form-grid" onSubmit={(event) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
              const mappedInternalStatus = submitter?.value === "delivery_exception" ? "delivery_exception" : "delivered";
              postAction(`/deliveries/${detail.id}/status-updates`, {
                provider_code: latestAssignment.provider_code,
                provider_assignment_id: latestAssignment.id,
                update_source_type: "internal_manual",
                provider_status_code: mappedInternalStatus === "delivered" ? "delivered" : "issue_reported",
                mapped_internal_status: mappedInternalStatus,
                submitted_by_ref: user?.email || "",
                submitted_by_display: user?.name || "",
                status_note: String(form.get("status_note") || "") || (mappedInternalStatus === "delivered" ? "Marked delivered by operator" : "Delivery exception recorded"),
                actual_delivery_cost_amount: String(form.get("actual_delivery_cost_amount") || "") || null,
              });
            }}>
              <label>Actual delivery cost<input name="actual_delivery_cost_amount" type="number" min="0" step="0.01" placeholder="0.00" /></label>
              <label className="settings-form-span">Status note<textarea name="status_note" rows={3} placeholder="Provider status update" /></label>
              <div className="action-row settings-form-span">
                <button className="dub-button dub-button-outline" type="submit" name="mapped_internal_status" value="delivered" disabled={actionMutation.isPending}>Delivered</button>
                <button className="dub-button dub-button-outline" type="submit" name="mapped_internal_status" value="delivery_exception" disabled={actionMutation.isPending}>Delivery exception</button>
              </div>
            </form>
          ) : null}
        </section>
      ) : null}

      {isPickupOrder && (canSendPickupNotification || canCompletePickup) ? (
        <section className="order-detail-card">
          <h3>Pickup execution</h3>
          <dl className="detail-grid">
            <div><dt>Location</dt><dd>{detail.pickup_location_label || detail.destination_label || "-"}</dd></div>
            <div><dt>Readiness</dt><dd>{titleCase(detail.pickup_availability_state || detail.pickup_readiness_policy || "ready")}</dd></div>
          </dl>
          {canSendPickupNotification ? (
            <form className="detail-form-grid" onSubmit={(event) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              postAction(`/deliveries/${detail.id}/pickup-notification`, { note: String(form.get("note") || "") || "Pickup ready at selected location." });
            }}>
              <label className="settings-form-span">Notification note<textarea name="note" rows={3} placeholder="Pickup ready note" /></label>
              <button className="dub-button dub-button-outline" type="submit" disabled={actionMutation.isPending}>Send pickup notification</button>
            </form>
          ) : null}
          {canCompletePickup ? (
            <button className="dub-button dub-button-outline" type="button" disabled={actionMutation.isPending} onClick={() => postAction(`/deliveries/${detail.id}/pickup-complete`, { note: "Pickup completed by operator." })}>Complete pickup</button>
          ) : null}
        </section>
      ) : null}

      {needsDeliveryMapping(detail) && can("order.reconciliation.retry") ? (
        <section className="order-detail-card">
          <h3>Delivery mapping repair</h3>
          <p className="muted">Repair the missing area/coverage mapping before the order moves further through dispatch.</p>
          <form className="detail-form-grid" onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            const selected = mappingOptions.find((option) => `${option.delivery_area_code}|${option.coverage_code}` === String(form.get("mapping_key") || ""));
            if (!selected) return;
            postAction(`/orders/${detail.id}/delivery-mapping`, {
              delivery_area_code: selected.delivery_area_code,
              coverage_code: selected.coverage_code,
              note: String(form.get("note") || "") || null,
            });
          }}>
            <label className="settings-form-span">Mapping<select name="mapping_key" required>
              <option value="">Select coverage mapping</option>
              {mappingOptions.map((option) => (
                <option key={`${option.delivery_area_code}|${option.coverage_code}`} value={`${option.delivery_area_code}|${option.coverage_code}`}>
                  {option.delivery_area_label || option.delivery_area_code} · {option.coverage_label || option.coverage_code}
                </option>
              ))}
            </select></label>
            <label className="settings-form-span">Note<textarea name="note" rows={3} placeholder="Mapping repair note" /></label>
            <button className="dub-button dub-button-outline" type="submit" disabled={actionMutation.isPending || !mappingOptions.length}>Save mapping</button>
          </form>
        </section>
      ) : null}

      <section id="sec-items" className="order-detail-card">
        <h3>Items</h3>
        <div className="detail-list">
          {detail.lines.map((line) => (
            <div key={line.id} className="detail-list-row">
              <span>{line.product_name_snapshot}</span>
              <strong>{line.quantity_ordered} x {money(line.line_total_amount)}</strong>
            </div>
          ))}
        </div>
      </section>

      <section id="sec-payment" className="order-detail-card">
        <h3>Payment</h3>
        <div className="detail-list">
          {detail.payment_snapshots.length ? detail.payment_snapshots.map((snapshot) => (
            <div key={snapshot.id} className="detail-list-row">
              <span>{snapshot.payment_provider_code} · {snapshot.provider_transaction_ref || "-"}</span>
              <strong>{titleCase(snapshot.verification_status)}</strong>
            </div>
          )) : <p className="muted">No payment snapshots recorded.</p>}
        </div>
        {can("payment_verification.review") ? (
          <form className="detail-form-grid" onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            postAction(`/orders/${detail.id}/payment-snapshots`, {
              payment_provider_code: String(form.get("payment_provider_code") || "manual"),
              provider_transaction_ref: String(form.get("provider_transaction_ref") || "") || null,
              amount_captured: Number(form.get("amount_captured") || 0),
              currency_code: "NGN",
              payment_status: String(form.get("payment_status") || "paid"),
              verification_status: String(form.get("verification_status") || "verified"),
              verification_source: "cart_titan_finance_review",
            });
            event.currentTarget.reset();
          }}>
            <label>Provider<input name="payment_provider_code" placeholder="paystack / seerbit" /></label>
            <label>Reference<input name="provider_transaction_ref" placeholder="Gateway reference" /></label>
            <label>Amount<input name="amount_captured" type="number" min="0" step="0.01" /></label>
            <label>Status<select name="payment_status"><option value="paid">Paid</option><option value="manual_review">Manual review</option><option value="failed">Failed</option></select></label>
            <label>Verification<select name="verification_status"><option value="verified">Verified</option><option value="mismatch">Mismatch</option><option value="pending">Pending</option></select></label>
            <button className="dub-button dub-button-outline" type="submit">Record payment</button>
          </form>
        ) : null}
      </section>

      {can("payment_verification.review") ? (
        <section id="sec-finance" className="order-detail-card">
          <h3>Finance note</h3>
          <form className="settings-form" onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            postAction(`/orders/${detail.id}/finance-notes`, { note: String(form.get("note") || "") });
            event.currentTarget.reset();
          }}>
            <label>Note<textarea name="note" rows={3} placeholder="Finance review note" /></label>
            <button className="dub-button dub-button-outline" type="submit">Add note</button>
          </form>
        </section>
      ) : null}

      {detail.resolutions.length ? (
        <section id="sec-resolution" className="order-detail-card">
          <h3>Resolution cases</h3>
          <div className="detail-list">
            {detail.resolutions.map((resolution) => (
              <div className="detail-list-row" key={resolution.id}>
                <span>{titleCase(resolution.resolution_type)} · {titleCase(resolution.current_status)}</span>
                <span className="action-row">
                  {can("refund.approve") || can("cancellation.approve") || can("exchange.approve") ? (
                    <button className="dub-button dub-button-outline" type="button" onClick={() => postAction(`/resolution-cases/${resolution.id}/approve`, { note: "Approved from Cart Titan", customer_visible_outcome: "Approved" })}>Approve</button>
                  ) : null}
                  {can("refund.initiate") ? (
                    <button className="dub-button dub-button-outline" type="button" onClick={() => postAction(`/resolution-cases/${resolution.id}/effects`, { effect_type: "refund", effect_status: "succeeded", target_system: "manual_finance", target_reference: detail.payment_snapshots[0]?.provider_transaction_ref || null, note: "Refund/reversal recorded by finance." })}>Record refund</button>
                  ) : null}
                </span>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      <section id="sec-comms" className="order-detail-card">
        <h3>Customer comms</h3>
        <p className="muted">{commsQuery.data?.summary.total_notifications || 0} notifications · {commsQuery.data?.summary.retryable || 0} retryable</p>
        <div className="action-row">
          <button className="dub-button dub-button-outline" type="button" disabled={replayMutation.isPending} onClick={() => replayMutation.mutate()}>Replay missing email</button>
          {replayMutation.data ? <span className="status-chip">{titleCase(replayMutation.data.status || replayMutation.data.reason || "Replay requested")}</span> : null}
        </div>
        <div className="detail-list">
          {(commsQuery.data?.items || []).map((item) => (
            <div key={item.notification_id} className="detail-list-row">
              <span>{item.event_label} · {item.recipient_email || "-"}</span>
              <strong>{titleCase(item.status)}</strong>
            </div>
          ))}
        </div>
      </section>

      <section id="sec-feedback" className="order-detail-card">
        <h3>Order feedback</h3>
        {detail.feedback?.request ? (
          <div className="detail-list">
            <div className="detail-list-row">
              <span>{detail.feedback.request.public_url || "Feedback link created"}</span>
              <strong>{titleCase(detail.feedback.request.status || "created")}</strong>
            </div>
            {detail.feedback.response ? (
              <div className="detail-list-row">
                <span>{detail.feedback.response.comments || "Feedback submitted"}</span>
                <strong>{detail.feedback.response.rating ?? "-"} / 5</strong>
              </div>
            ) : null}
            {(detail.feedback.media || []).map((item) => (
              <div className="detail-list-row" key={item.id || item.url}>
                <span>{item.label || item.file_name || "Feedback media"}</span>
                {item.url ? <a href={item.url} target="_blank" rel="noreferrer">Open</a> : <strong>-</strong>}
              </div>
            ))}
          </div>
        ) : <p className="muted">No feedback link has been created for this order.</p>}
        <div className="action-row">
          {detail.feedback?.request?.public_url ? <button className="dub-button dub-button-outline" type="button" onClick={() => navigator.clipboard?.writeText(detail.feedback?.request?.public_url || "")}>Copy link</button> : null}
          <button className="dub-button dub-button-outline" type="button" disabled={feedbackMutation.isPending} onClick={() => feedbackMutation.mutate()}>{detail.feedback?.request ? "Create new link" : "Create link"}</button>
        </div>
      </section>

        </main>
        <aside className="ct-order-detail-side">
      <section id="sec-audit" className="order-detail-card">
        <h3>Timeline</h3>
        <div className="detail-list">
          {(timelineQuery.data || []).map((entry, index) => (
            <div key={`${entry.event_type}-${entry.occurred_at}-${index}`} className="detail-list-row">
              <span>{titleCase(entry.event_type)} · {entry.actor || entry.source}</span>
              <strong>{dateTime(entry.occurred_at)}</strong>
            </div>
          ))}
        </div>
      </section>
        </aside>
      </div>
    </Wrapper>
  );
};
