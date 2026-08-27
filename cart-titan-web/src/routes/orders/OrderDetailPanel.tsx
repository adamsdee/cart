import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, postJson } from "../../shared/api/client";
import type { CustomerComms, OrderDetail, TimelineEntry } from "../../shared/api/types";
import { money, dateTime, titleCase } from "../../shared/formatting/format";
import { ErrorState, LoadingState } from "../../shared/ui/StateViews";
import { hasPermission } from "../../app/access";
import { useAuth } from "../../shared/auth/AuthContext";

type Props = {
  orderId: string;
  routeKind: "orders" | "logistics" | "finance";
  onClose: () => void;
  variant?: "drawer" | "page";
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

  if (detailQuery.isLoading) return <LoadingState label="Loading order detail" />;
  if (detailQuery.isError) return <ErrorState message={detailQuery.error.message} onRetry={() => void detailQuery.refetch()} />;

  const detail = detailQuery.data;
  if (!detail) return null;

  const latestAssignment = detail.assignments[0];
  const can = (permission: string) => hasPermission(user, permission);
  const postAction = (path: string, payload?: unknown) => actionMutation.mutate({ path, payload });

  const Wrapper = variant === "page" ? "section" : "aside";

  return (
    <Wrapper className={variant === "page" ? "order-detail-page" : "drawer order-detail-drawer"} data-route-detail={routeKind}>
      <div className="dub-card-head">
        <div>
          <p className="dub-card-label">{detail.external_order_ref}</p>
          <h2 className="dub-heading-sm">{detail.customer_name_snapshot}</h2>
        </div>
        <button className={variant === "page" ? "dub-button secondary" : "icon-btn"} type="button" onClick={onClose} aria-label="Close order detail">
          {variant === "page" ? "Back to queue" : "x"}
        </button>
      </div>

      {actionMutation.isError ? <p className="form-error">{actionMutation.error.message}</p> : null}

      <section className="order-drawer-card">
        <h3>Operational state</h3>
        <div className="settings-pills">
          <span className="status-chip">{titleCase(detail.current_status)}</span>
          <span className="status-chip">{titleCase(detail.payment_state)}</span>
          <span className="status-chip">{detail.fulfillment_option_label || detail.fulfillment_label || titleCase(detail.route_code)}</span>
        </div>
        <dl className="detail-grid">
          <div><dt>Total</dt><dd>{money(detail.order_total_amount)}</dd></div>
          <div><dt>Delivery charge</dt><dd>{money(detail.checkout_delivery_charge_amount)}</dd></div>
          <div><dt>Odoo SO</dt><dd>{detail.odoo_sale_order_ref || "-"}</dd></div>
          <div><dt>Destination</dt><dd>{detail.destination_label || detail.delivery_address_label || "-"}</dd></div>
        </dl>
      </section>

      <section className="order-drawer-card">
        <h3>Actions</h3>
        <div className="action-row">
          {can("print_batch.create") ? <button className="dub-button secondary" onClick={() => postAction("/orders/print-batches", { order_operation_ids: [detail.id], note: "Single slip printed" })}>Print slip</button> : null}
          {can("order.pack.mark") ? <button className="dub-button secondary" onClick={() => postAction(`/orders/${detail.id}/mark-picked`, { note: "Packed by picker and sent for QC" })}>Mark picked</button> : null}
          {can("qc.perform") ? <button className="dub-button secondary" onClick={() => postAction(`/orders/${detail.id}/mark-ready`, { qc_note: "QC passed" })}>QC passed</button> : null}
          {can("qc.perform") ? <button className="dub-button secondary" onClick={() => postAction(`/orders/${detail.id}/return-for-rework`, { qc_note: "Returned for packing correction" })}>Return for rework</button> : null}
          {can("provider.assign") ? <button className="dub-button secondary" onClick={() => postAction(`/deliveries/${detail.id}/assign-provider`, { provider_code: "fez", provider_mode: "sheet_update", note: "Assigned from Cart Titan" })}>Assign FEZ</button> : null}
          {can("handover.record") ? <button className="dub-button secondary" onClick={() => postAction(`/deliveries/${detail.id}/handover`, { handover_mode: "provider_dispatch", handover_party_type: "provider", handover_party_ref: "FEZ", note: "Handed over for delivery" })}>Handover</button> : null}
          {can("provider_status.update") && latestAssignment ? (
            <>
              <button className="dub-button secondary" onClick={() => postAction(`/deliveries/${detail.id}/status-updates`, { provider_code: latestAssignment.provider_code, provider_assignment_id: latestAssignment.id, update_source_type: "internal_manual", provider_status_code: "delivered", mapped_internal_status: "delivered", status_note: "Marked delivered by operator" })}>Delivered</button>
              <button className="dub-button secondary" onClick={() => postAction(`/deliveries/${detail.id}/status-updates`, { provider_code: latestAssignment.provider_code, provider_assignment_id: latestAssignment.id, update_source_type: "internal_manual", provider_status_code: "exception", mapped_internal_status: "delivery_exception", status_note: "Delivery exception recorded" })}>Exception</button>
            </>
          ) : null}
          {can("payment_verification.review") || can("exception.manage") ? <button className="dub-button secondary" onClick={() => postAction(`/orders/${detail.id}/send-to-finance-review`, { note: "Flagged for finance-side review from Cart Titan." })}>Finance review</button> : null}
          {can("resolution.case.create") ? <button className="dub-button secondary" onClick={() => postAction(`/orders/${detail.id}/resolution-cases`, { resolution_type: "cancellation", request_source: "customer_contact", request_channel: "operator", request_reason_code: "customer_request", request_reason_note: "Opened from order detail.", financial_effect_mode: "refund_required" })}>Open cancellation</button> : null}
        </div>
      </section>

      <section className="order-drawer-card">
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

      <section className="order-drawer-card">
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
            <button className="dub-button secondary" type="submit">Record payment</button>
          </form>
        ) : null}
      </section>

      {can("payment_verification.review") ? (
        <section className="order-drawer-card">
          <h3>Finance note</h3>
          <form className="settings-form" onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            postAction(`/orders/${detail.id}/finance-notes`, { note: String(form.get("note") || "") });
            event.currentTarget.reset();
          }}>
            <label>Note<textarea name="note" rows={3} placeholder="Finance review note" /></label>
            <button className="dub-button secondary" type="submit">Add note</button>
          </form>
        </section>
      ) : null}

      {detail.resolutions.length ? (
        <section className="order-drawer-card">
          <h3>Resolution cases</h3>
          <div className="detail-list">
            {detail.resolutions.map((resolution) => (
              <div className="detail-list-row" key={resolution.id}>
                <span>{titleCase(resolution.resolution_type)} · {titleCase(resolution.current_status)}</span>
                <span className="action-row">
                  {can("refund.approve") || can("cancellation.approve") || can("exchange.approve") ? (
                    <button className="dub-button secondary" type="button" onClick={() => postAction(`/resolution-cases/${resolution.id}/approve`, { note: "Approved from Cart Titan", customer_visible_outcome: "Approved" })}>Approve</button>
                  ) : null}
                  {can("refund.initiate") ? (
                    <button className="dub-button secondary" type="button" onClick={() => postAction(`/resolution-cases/${resolution.id}/effects`, { effect_type: "refund", effect_status: "succeeded", target_system: "manual_finance", target_reference: detail.payment_snapshots[0]?.provider_transaction_ref || null, note: "Refund/reversal recorded by finance." })}>Record refund</button>
                  ) : null}
                </span>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      <section className="order-drawer-card">
        <h3>Customer comms</h3>
        <p className="muted">{commsQuery.data?.summary.total_notifications || 0} notifications · {commsQuery.data?.summary.retryable || 0} retryable</p>
        <div className="detail-list">
          {(commsQuery.data?.items || []).map((item) => (
            <div key={item.notification_id} className="detail-list-row">
              <span>{item.event_label} · {item.recipient_email || "-"}</span>
              <strong>{titleCase(item.status)}</strong>
            </div>
          ))}
        </div>
      </section>

      <section className="order-drawer-card">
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
    </Wrapper>
  );
};
