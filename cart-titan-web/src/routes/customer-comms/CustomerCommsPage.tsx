import { customerMessageLabel, customerMessageStatus } from "../../shared/formatting/customerComms";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, ArrowUpRight, CheckCircle2, Clock3, Mail, RefreshCw, RotateCcw, Search, Send, XCircle } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, postJson } from "../../shared/api/client";
import type { CustomerComms, OrderDetail } from "../../shared/api/types";
import { dateTime, money, titleCase } from "../../shared/formatting/format";
import { PageHeader } from "../../shared/ui/PageHeader";
import { EmptyState, ErrorState, LoadingState } from "../../shared/ui/StateViews";

const commsStatusTone = (status?: string | null) => {
  const value = String(status || "").toLowerCase();
  if (["sent", "delivered", "success", "ok"].includes(value)) return "success";
  if (["failed", "send_failed", "bounced", "suppressed", "complaint", "unknown"].includes(value)) return "danger";
  if (["pending", "processing", "queued", "delayed", "paused", "held", "accepted"].includes(value)) return "pending";
  return "neutral";
};

const commsStatusIcon = (status?: string | null) => {
  const tone = commsStatusTone(status);
  if (tone === "success") return CheckCircle2;
  if (tone === "danger") return XCircle;
  if (tone === "pending") return Clock3;
  return Mail;
};

const latestNotification = (comms?: CustomerComms | null) => {
  if (!comms?.items?.length) return null;
  return [...comms.items].sort((left, right) => {
    const leftTime = new Date(left.last_attempted_at || left.created_at).getTime();
    const rightTime = new Date(right.last_attempted_at || right.created_at).getTime();
    return rightTime - leftTime;
  })[0];
};

const uniqueEventCount = (comms?: CustomerComms | null) => new Set((comms?.items || []).map((item) => item.event_type)).size;

export const CustomerCommsPage = () => {
  const [params, setParams] = useSearchParams();
  const orderId = params.get("order") || "";
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const detailQuery = useQuery({ queryKey: ["orders", orderId, "detail"], enabled: Boolean(orderId), queryFn: () => api<OrderDetail>(`/orders/${orderId}`) });
  const commsQuery = useQuery({ queryKey: ["orders", orderId, "customer-comms"], enabled: Boolean(orderId), queryFn: () => api<CustomerComms>(`/orders/${orderId}/customer-comms`) });
  const retryMutation = useMutation({
    mutationFn: (notificationId: string) => postJson(`/orders/${orderId}/customer-comms/${notificationId}/retry`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["orders", orderId, "customer-comms"] }),
  });

  const detail = detailQuery.data;
  const comms = commsQuery.data;
  const latest = latestNotification(comms);
  const latestTone = commsStatusTone(latest ? customerMessageStatus(latest) : comms?.summary.latest_status);
  const LatestIcon = commsStatusIcon(latest ? customerMessageStatus(latest) : comms?.summary.latest_status);
  const hasComms = Boolean(comms && (comms.status === "available" || comms.status === "ok"));

  return (
    <div className="route-stack customer-comms-workspace" data-route="customer-comms">
      <PageHeader
        kicker="Customer comms"
        title="Notification trace"
        copy="Customer-facing email state for the selected order."
        actions={
          <div className="customer-comms-actions">
            {detail ? (
              <button className="dub-button dub-button-outline compact-btn" type="button" onClick={() => navigate(`/orders/${detail.id}`)}>
                <ArrowLeft size={14} />Back to order
              </button>
            ) : null}
            <form className="customer-comms-search" onSubmit={(event) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              setParams({ order: String(form.get("order") || "").trim() });
            }}>
              <Search size={15} />
              <input name="order" defaultValue={orderId} placeholder="Cart Titan order ID" />
              <button className="dub-button dub-button-outline compact-btn" type="submit">Load</button>
            </form>
          </div>
        }
      />
      {!orderId ? <EmptyState title="Enter an order operation ID" copy="Open this page from an order detail drawer or paste the Cart Titan operation ID." /> : null}
      {detailQuery.isLoading || commsQuery.isLoading ? <LoadingState label="Loading customer comms" /> : null}
      {detailQuery.isError ? <ErrorState message={detailQuery.error.message} onRetry={() => void detailQuery.refetch()} /> : null}
      {detail && !detailQuery.isLoading ? (
        <div className="customer-comms-shell">
          <section className="customer-comms-context dub-card">
            <div>
              <p className="dub-card-label">Order</p>
              <h2>{detail.external_order_ref}</h2>
              <p>{detail.customer_name_snapshot}</p>
            </div>
            <div className="customer-comms-context-grid">
              <span><b>Status</b>{titleCase(detail.current_status)}</span>
              <span><b>Total</b>{money(detail.order_total_amount)}</span>
              <span><b>Channel</b>{titleCase(detail.channel_code)}</span>
              <span><b>Placed</b>{dateTime(detail.placed_at || detail.created_at)}</span>
            </div>
          </section>

          <section className={`customer-comms-health dub-card is-${latestTone}`}>
            <div className="customer-comms-health-icon"><LatestIcon size={18} /></div>
            <div>
              <p className="dub-card-label">Latest state</p>
              <h2>{commsQuery.isError ? "Bridge unavailable" : latest ? customerMessageLabel(latest) : "No activity"}</h2>
              <p>{commsQuery.isError ? commsQuery.error.message : latest?.event_label || comms?.summary.latest_event_label || "No customer notification has been recorded for this order."}</p>
            </div>
          </section>

          {comms?.summary.sending_paused ? <div className="ct-detail-note" role="status"><strong>Automated customer sending is paused</strong><span>Messages remain queued while email delivery is repaired.</span></div> : null}

          <section className="customer-comms-metrics">
            <article className="dub-card customer-comms-metric"><span>Total</span><strong>{comms?.summary.total_notifications ?? 0}</strong></article>
            <article className="dub-card customer-comms-metric"><span>Delivered</span><strong>{comms?.summary.delivered ?? 0}</strong></article>
            <article className="dub-card customer-comms-metric"><span>In flight</span><strong>{(comms?.summary.pending ?? 0) + (comms?.summary.processing ?? 0)}</strong></article>
            <article className="dub-card customer-comms-metric"><span>Retryable</span><strong>{comms?.summary.retryable ?? 0}</strong></article>
          </section>

          <section className="customer-comms-grid">
            <div className="customer-comms-main dub-card">
              <div className="dub-card-head">
                <div>
                  <p className="dub-card-label">Timeline</p>
                  <h2 className="dub-heading-sm">Message events</h2>
                </div>
                <button className="dub-button dub-button-outline compact-btn" type="button" onClick={() => void commsQuery.refetch()}>
                  <RefreshCw size={14} />Refresh
                </button>
              </div>
              {commsQuery.isError ? (
                <div className="customer-comms-empty is-danger"><AlertTriangle size={18} /><strong>Customer comms bridge unavailable</strong><span>{commsQuery.error.message}</span></div>
              ) : !hasComms || !comms?.items.length ? (
                <div className="customer-comms-empty"><Mail size={18} /><strong>No customer notifications recorded</strong><span>{comms?.unavailable_reason || "There are no persisted email notifications for this order yet."}</span></div>
              ) : (
                <div className="customer-comms-event-list">
                  {comms.items.map((item) => {
                    const Icon = commsStatusIcon(customerMessageStatus(item));
                    const tone = commsStatusTone(customerMessageStatus(item));
                    return (
                      <article className={`customer-comms-event is-${tone}`} key={item.notification_id}>
                        <span className="customer-comms-event-icon"><Icon size={15} /></span>
                        <div className="customer-comms-event-body">
                          <div className="customer-comms-event-head">
                            <div>
                              <strong>{item.event_label}</strong>
                              <p>{item.subject || item.event_type}</p>
                            </div>
                            <span className={`status-chip customer-comms-status is-${tone}`}>{customerMessageLabel(item)}</span>
                          </div>
                          <div className="customer-comms-event-meta">
                            <span>{item.recipient_email || comms.customer_email || "No recipient captured"}</span>
                            <span>{dateTime(item.last_attempted_at || item.created_at)}</span>
                            <span>{item.attempt_count} / {item.max_attempts} attempts</span>
                          </div>
                          {item.delivery_reason ? <div className="customer-comms-failure">{item.delivery_reason}{item.delivery_at ? ` · ${dateTime(item.delivery_at)}` : ""}</div> : null}
                          {item.failure_reason ? <div className="customer-comms-failure">{item.failure_reason}</div> : null}
                        </div>
                        <div className="customer-comms-event-action">
                          {item.can_retry ? (
                            <button className="dub-button dub-button-outline compact-btn" type="button" disabled={retryMutation.isPending} onClick={() => retryMutation.mutate(item.notification_id)}>
                              <RotateCcw size={14} />Retry
                            </button>
                          ) : null}
                        </div>
                      </article>
                    );
                  })}
                </div>
              )}
            </div>

            <aside className="customer-comms-side">
              <section className="dub-card customer-comms-side-card">
                <p className="dub-card-label">Recipient</p>
                <h3>{comms?.customer_name || detail.customer_name_snapshot}</h3>
                <p>{comms?.customer_email || latest?.recipient_email || "No recipient email captured"}</p>
              </section>
              <section className="dub-card customer-comms-side-card">
                <p className="dub-card-label">Coverage</p>
                <div className="customer-comms-side-grid">
                  <span><b>{uniqueEventCount(comms)}</b>Event types</span>
                  <span><b>{comms?.summary.failed ?? 0}</b>Failed</span>
                  <span><b>{comms?.summary.suppressed ?? 0}</b>Suppressed</span>
                  <span><b>{comms?.summary.processing ?? 0}</b>Processing</span>
                </div>
              </section>
              <section className="dub-card customer-comms-side-card">
                <p className="dub-card-label">Latest notification</p>
                {latest ? (
                  <>
                    <h3>{latest.event_label}</h3>
                    <p>{latest.subject || latest.event_type}</p>
                    <div className="customer-comms-latest-row"><Send size={14} /><span>{dateTime(latest.last_attempted_at || latest.created_at)}</span></div>
                    {latest.status === "pending" && !comms?.summary.sending_paused && latest.delivery_status !== "held" && latest.next_attempt_at ? <div className="customer-comms-latest-row"><Clock3 size={14} /><span>{dateTime(latest.next_attempt_at)}</span></div> : null}
                  </>
                ) : (
                  <p>No latest notification yet.</p>
                )}
              </section>
              {comms?.source_ref ? (
                <section className="dub-card customer-comms-side-card">
                  <p className="dub-card-label">Ymir source</p>
                  <a className="customer-comms-source" href={`/orders/${detail.id}`}>
                    <span>{comms.source_ref}</span>
                    <ArrowUpRight size={14} />
                  </a>
                </section>
              ) : null}
            </aside>
          </section>
        </div>
      ) : null}
    </div>
  );
};
