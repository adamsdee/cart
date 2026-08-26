import { useMemo, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { api, postJson } from "../../shared/api/client";
import type { OrderQueueItem, QueueResponse } from "../../shared/api/types";
import { money, dateTime, titleCase } from "../../shared/formatting/format";
import { PageHeader } from "../../shared/ui/PageHeader";
import { QueueRail } from "../../shared/ui/QueueRail";
import { DataTable } from "../../shared/ui/DataTable";
import { ErrorState, LoadingState } from "../../shared/ui/StateViews";
import { OrderDetailPanel } from "./OrderDetailPanel";
import { hasPermission } from "../../app/access";
import { useAuth } from "../../shared/auth/AuthContext";

type QueueKind = "orders" | "logistics" | "finance";

const routeConfig = {
  orders: {
    queryKey: "orders",
    endpoint: "/orders",
    defaultBucket: "needs_printing",
    title: "Orders",
    kicker: "Order processing",
    copy: "Print, pack, QC, and resolve pre-handover work from one route-owned queue.",
  },
  logistics: {
    queryKey: "deliveries",
    endpoint: "/deliveries",
    defaultBucket: "ready",
    title: "Logistics",
    kicker: "Dispatch and provider follow-up",
    copy: "Assign providers, record handovers, and follow post-ready fulfillment without entering Woo.",
  },
  finance: {
    queryKey: "finance",
    endpoint: "/orders",
    defaultBucket: "finance_all",
    title: "Finance review",
    kicker: "Cross-order finance queue",
    copy: "Review payment and settlement-sensitive order records across operational statuses.",
  },
} satisfies Record<QueueKind, Record<string, string>>;

const csv = (rows: OrderQueueItem[]) => {
  const header = ["Order", "Customer", "Status", "Payment", "Total", "Delivery", "Provider", "Latest event"];
  const body = rows.map((row) => [
    row.external_order_ref,
    row.customer_name,
    row.current_status,
    row.payment_state,
    String(row.order_total_amount),
    String(row.checkout_delivery_charge_amount || ""),
    row.latest_provider_code || "",
    row.latest_operational_event_at,
  ]);
  return [header, ...body].map((line) => line.map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(",")).join("\n");
};

export const OperationalQueueRoute = ({ kind }: { kind: QueueKind }) => {
  const { user } = useAuth();
  const config = routeConfig[kind];
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [activeOrderId, setActiveOrderId] = useState<string | null>(null);
  const [params, setParams] = useSearchParams();
  const bucket = params.get("bucket") || config.defaultBucket;
  const search = params.get("search") || "";
  const fulfillment = params.get("fulfillment") || "";
  const limit = Number(params.get("limit") || 25);
  const offset = Number(params.get("offset") || 0);

  const setRouteState = (next: Record<string, string | number | null>) => {
    const updated = new URLSearchParams(params);
    Object.entries(next).forEach(([key, value]) => {
      if (value === null || value === "") updated.delete(key);
      else updated.set(key, String(value));
    });
    setParams(updated);
  };

  const query = useQuery({
    queryKey: [config.queryKey, bucket, search, fulfillment, limit, offset],
    queryFn: () => {
      const requestParams = new URLSearchParams({ bucket, limit: String(limit), offset: String(offset) });
      if (search) requestParams.set("search", search);
      if (fulfillment) requestParams.set("fulfillment", fulfillment);
      return api<QueueResponse>(`${config.endpoint}?${requestParams.toString()}`);
    },
  });

  const printMutation = useMutation({
    mutationFn: (ids: string[]) => postJson("/orders/print-batches", { order_operation_ids: ids, note: "Batch printed from Cart Titan" }),
    onSuccess: async () => {
      setSelected(new Set());
      await queryClient.invalidateQueries({ queryKey: [config.queryKey] });
    },
  });

  const visibleRows = query.data?.items || [];
  const selectedRows = useMemo(() => visibleRows.filter((row) => selected.has(row.id)), [selected, visibleRows]);
  const allSelected = visibleRows.length > 0 && visibleRows.every((row) => selected.has(row.id));

  const columns = [
    ...(kind === "orders" || kind === "finance"
      ? [{
          key: "select",
          header: <input type="checkbox" aria-label="Select all visible rows" checked={allSelected} onChange={(event) => setSelected(event.target.checked ? new Set(visibleRows.map((row) => row.id)) : new Set())} />,
          render: (row: OrderQueueItem) => <input type="checkbox" aria-label={`Select ${row.external_order_ref}`} checked={selected.has(row.id)} onChange={(event) => {
            event.stopPropagation();
            const next = new Set(selected);
            if (event.target.checked) next.add(row.id);
            else next.delete(row.id);
            setSelected(next);
          }} />,
        }]
      : []),
    {
      key: "order",
      header: "Order",
      render: (row: OrderQueueItem) => (
        <div>
          <strong>{row.external_order_ref}</strong>
          <p className="row-subtitle">{row.customer_name}</p>
        </div>
      ),
    },
    { key: "status", header: "Status", render: (row: OrderQueueItem) => <span className="status-chip">{titleCase(row.current_status)}</span> },
    { key: "fulfillment", header: "Fulfillment", render: (row: OrderQueueItem) => row.fulfillment_option_label || row.fulfillment_label || titleCase(row.route_code) },
    { key: "payment", header: "Payment", render: (row: OrderQueueItem) => `${titleCase(row.payment_state)}${row.verification_status ? ` / ${titleCase(row.verification_status)}` : ""}` },
    { key: "total", header: "Total", render: (row: OrderQueueItem) => money(row.order_total_amount) },
    { key: "latest", header: "Latest event", render: (row: OrderQueueItem) => dateTime(row.latest_operational_event_at) },
  ];

  return (
    <div className={`route-stack ${activeOrderId ? "has-route-drawer" : ""}`} data-route={kind}>
      <PageHeader
        kicker={config.kicker}
        title={config.title}
        copy={config.copy}
        actions={
          <div className="hero-actions">
            {kind === "orders" && hasPermission(user, "print_batch.create") ? (
              <button className="dub-button primary" type="button" disabled={!selected.size || printMutation.isPending} onClick={() => printMutation.mutate([...selected])}>
                Print selected
              </button>
            ) : null}
            {kind === "finance" ? (
              <button className="dub-button secondary" type="button" disabled={!selectedRows.length} onClick={() => {
                const blob = new Blob([csv(selectedRows)], { type: "text/csv" });
                const url = URL.createObjectURL(blob);
                const link = document.createElement("a");
                link.href = url;
                link.download = "cart-titan-finance-review.csv";
                link.click();
                URL.revokeObjectURL(url);
              }}>
                Export selected
              </button>
            ) : null}
          </div>
        }
      />
      <section className="orders-list-body">
        {query.data ? (
          <QueueRail
            buckets={query.data.buckets}
            activeBucket={bucket}
            onBucketChange={(nextBucket) => {
              setSelected(new Set());
              setRouteState({ bucket: nextBucket, offset: 0 });
            }}
            fulfillmentFilters={query.data.fulfillment_filters}
            activeFulfillment={fulfillment}
            onFulfillmentChange={(nextFulfillment) => setRouteState({ fulfillment: nextFulfillment, offset: 0 })}
          />
        ) : null}
        <div className="queue-main">
          <form className="settings-search" onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            setRouteState({ search: String(form.get("search") || ""), offset: 0 });
          }}>
            <input name="search" defaultValue={search} placeholder="Search order, customer, channel, or provider" />
            <button className="dub-button secondary" type="submit">Search</button>
          </form>
          {query.isLoading ? <LoadingState label={`Loading ${config.title.toLowerCase()}`} /> : null}
          {query.isError ? <ErrorState message={query.error.message} onRetry={() => void query.refetch()} /> : null}
          {query.data ? (
            <>
              <DataTable rows={visibleRows} columns={columns} emptyTitle="No orders in this bucket" onRowClick={(row) => setActiveOrderId(row.id)} />
              <div className="pagination-row">
                <span>{query.data.total} total · showing {query.data.offset + 1}-{Math.min(query.data.offset + query.data.limit, query.data.total)}</span>
                <div className="action-row">
                  <button className="dub-button secondary" type="button" disabled={offset <= 0} onClick={() => setRouteState({ offset: Math.max(0, offset - limit) })}>Previous</button>
                  <button className="dub-button secondary" type="button" disabled={offset + limit >= query.data.total} onClick={() => setRouteState({ offset: offset + limit })}>Next</button>
                </div>
              </div>
            </>
          ) : null}
        </div>
      </section>
      {activeOrderId ? <OrderDetailPanel orderId={activeOrderId} routeKind={kind} onClose={() => setActiveOrderId(null)} /> : null}
    </div>
  );
};
