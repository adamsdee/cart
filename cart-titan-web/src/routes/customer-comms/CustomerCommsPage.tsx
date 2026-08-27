import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { api, postJson } from "../../shared/api/client";
import type { CustomerComms, OrderDetail } from "../../shared/api/types";
import { dateTime, titleCase } from "../../shared/formatting/format";
import { PageHeader } from "../../shared/ui/PageHeader";
import { DataTable } from "../../shared/ui/DataTable";
import { EmptyState, ErrorState, LoadingState } from "../../shared/ui/StateViews";

export const CustomerCommsPage = () => {
  const [params, setParams] = useSearchParams();
  const orderId = params.get("order") || "";
  const queryClient = useQueryClient();
  const detailQuery = useQuery({ queryKey: ["orders", orderId, "detail"], enabled: Boolean(orderId), queryFn: () => api<OrderDetail>(`/orders/${orderId}`) });
  const commsQuery = useQuery({ queryKey: ["orders", orderId, "customer-comms"], enabled: Boolean(orderId), queryFn: () => api<CustomerComms>(`/orders/${orderId}/customer-comms`) });
  const retryMutation = useMutation({
    mutationFn: (notificationId: string) => postJson(`/orders/${orderId}/customer-comms/${notificationId}/retry`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["orders", orderId, "customer-comms"] }),
  });

  return (
    <div className="route-stack" data-route="customer-comms">
      <PageHeader kicker="Customer comms" title="Order notification trace" copy="Inspect confirmation, status, pickup, and failed customer-message events for one order." />
      <form className="settings-search" onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        setParams({ order: String(form.get("order") || "").trim() });
      }}>
        <input name="order" defaultValue={orderId} placeholder="Cart Titan order operation ID" />
        <button className="dub-button dub-button-outline" type="submit">Load</button>
      </form>
      {!orderId ? <EmptyState title="Enter an order operation ID" copy="Open this page from an order detail drawer or paste the Cart Titan operation ID." /> : null}
      {detailQuery.isLoading || commsQuery.isLoading ? <LoadingState label="Loading customer comms" /> : null}
      {detailQuery.isError ? <ErrorState message={detailQuery.error.message} onRetry={() => void detailQuery.refetch()} /> : null}
      {commsQuery.isError ? <ErrorState message={commsQuery.error.message} onRetry={() => void commsQuery.refetch()} /> : null}
      {detailQuery.data && commsQuery.data ? (
        <>
          <section className="metric-grid">
            <div className="dub-card metric-card"><p className="dub-card-label">Order</p><strong>{detailQuery.data.external_order_ref}</strong></div>
            <div className="dub-card metric-card"><p className="dub-card-label">Total</p><strong>{commsQuery.data.summary.total_notifications}</strong></div>
            <div className="dub-card metric-card"><p className="dub-card-label">Failed</p><strong>{commsQuery.data.summary.failed}</strong></div>
            <div className="dub-card metric-card"><p className="dub-card-label">Retryable</p><strong>{commsQuery.data.summary.retryable}</strong></div>
          </section>
          <DataTable
            rows={commsQuery.data.items.map((item) => ({ id: item.notification_id, ...item }))}
            columns={[
              { key: "event", header: "Event", render: (item) => <div><strong>{item.event_label}</strong><p className="row-subtitle">{item.subject || item.event_type}</p></div> },
              { key: "recipient", header: "Recipient", render: (item) => item.recipient_email || "-" },
              { key: "status", header: "Status", render: (item) => <span className="status-chip">{titleCase(item.status)}</span> },
              { key: "last", header: "Last attempt", render: (item) => dateTime(item.last_attempted_at || item.created_at) },
              { key: "action", header: "", render: (item) => item.can_retry ? <button className="dub-button dub-button-outline" type="button" disabled={retryMutation.isPending} onClick={() => retryMutation.mutate(item.notification_id)}>Retry</button> : null },
            ]}
            emptyTitle="No customer notifications recorded"
          />
        </>
      ) : null}
    </div>
  );
};
