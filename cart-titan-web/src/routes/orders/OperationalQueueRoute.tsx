import { useMemo, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, postJson } from "../../shared/api/client";
import type { OrderQueueItem, QueueResponse } from "../../shared/api/types";
import { money, dateTime, titleCase } from "../../shared/formatting/format";
import { PageHeader } from "../../shared/ui/PageHeader";
import { QueueRail } from "../../shared/ui/QueueRail";
import { DataTable } from "../../shared/ui/DataTable";
import { ErrorState, LoadingState } from "../../shared/ui/StateViews";
import { hasPermission } from "../../app/access";
import { useAuth } from "../../shared/auth/AuthContext";
import { getPrintBlockReason, openPackingSlipPdf } from "../../shared/orders/packingSlips";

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

const routePath = (kind: QueueKind) => (kind === "finance" ? "/finance-review" : `/${kind}`);

const bucketCount = (queue: QueueResponse | undefined, key: string) => queue?.buckets.find((bucket) => bucket.key === key)?.count || 0;

const csv = (rows: OrderQueueItem[]) => {
  const header = ["Order", "Customer", "Status", "Payment", "Total", "Delivery", "Provider", "Fulfillment", "Service level", "Latest event"];
  const body = rows.map((row) => [
    row.external_order_ref,
    row.customer_name,
    row.current_status,
    row.payment_state,
    String(row.order_total_amount),
    String(row.checkout_delivery_charge_amount || ""),
    row.latest_provider_code || "",
    row.fulfillment_option_label || row.fulfillment_label || row.fulfillment_method_code || "",
    row.service_level_code || "",
    row.latest_operational_event_at,
  ]);
  return [header, ...body].map((line) => line.map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(",")).join("\n");
};

const downloadCsv = (rows: OrderQueueItem[], filename: string) => {
  const blob = new Blob([csv(rows)], { type: "text/csv" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
};

export const OperationalQueueRoute = ({ kind }: { kind: QueueKind }) => {
  const { user } = useAuth();
  const config = routeConfig[kind];
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [params, setParams] = useSearchParams();
  const bucket = params.get("bucket") || config.defaultBucket;
  const search = params.get("search") || "";
  const fulfillment = params.get("fulfillment") || "";
  const serviceLevel = params.get("service_level") || "";
  const dateFrom = params.get("date_from") || "";
  const dateTo = params.get("date_to") || "";
  const limit = Number(params.get("limit") || 25);
  const offset = Number(params.get("offset") || 0);
  const [quickPickOpen, setQuickPickOpen] = useState(false);
  const [quickPickFeedback, setQuickPickFeedback] = useState("");
  const [queueError, setQueueError] = useState("");

  const setRouteState = (next: Record<string, string | number | null>) => {
    const updated = new URLSearchParams(params);
    Object.entries(next).forEach(([key, value]) => {
      if (value === null || value === "") updated.delete(key);
      else updated.set(key, String(value));
    });
    setParams(updated);
  };

  const query = useQuery({
    queryKey: [config.queryKey, bucket, search, fulfillment, serviceLevel, dateFrom, dateTo, limit, offset],
    queryFn: () => {
      const requestParams = new URLSearchParams({ bucket, limit: String(limit), offset: String(offset) });
      if (search) requestParams.set("search", search);
      if (fulfillment) requestParams.set("fulfillment", fulfillment);
      if (serviceLevel) requestParams.set("service_level", serviceLevel);
      if (dateFrom) requestParams.set("date_from", dateFrom);
      if (dateTo) requestParams.set("date_to", dateTo);
      return api<QueueResponse>(`${config.endpoint}?${requestParams.toString()}`);
    },
  });

  const printMutation = useMutation({
    mutationFn: async (ids: string[]) => {
      const blocked = ids
        .map((id) => visibleRows.find((row) => row.id === id))
        .map((order) => ({ order, reason: getPrintBlockReason(order) }))
        .find((item) => item.reason);
      if (blocked) {
        throw new Error(`${blocked.order?.external_order_ref || "Order"} cannot be printed: ${blocked.reason}`);
      }
      await openPackingSlipPdf(ids, ids.length === 1 ? "Single slip printed" : "Batch printed from Cart Titan");
    },
    onSuccess: async () => {
      setSelected(new Set());
      await queryClient.invalidateQueries({ queryKey: [config.queryKey] });
    },
    onError: (error) => setQueueError(error.message),
  });

  const quickPickMutation = useMutation({
    mutationFn: (orderOperationId: string) => postJson(`/orders/${orderOperationId}/mark-picked`, { note: "Marked picked from quick scan lane" }),
    onSuccess: async (_data, orderOperationId) => {
      setQuickPickFeedback(`Marked ${orderOperationId.slice(0, 8)} as picked.`);
      await queryClient.invalidateQueries({ queryKey: [config.queryKey] });
    },
    onError: (error) => setQueueError(error.message),
  });

  const visibleRows = query.data?.items || [];
  const selectedRows = useMemo(() => visibleRows.filter((row) => selected.has(row.id)), [selected, visibleRows]);
  const allSelected = visibleRows.length > 0 && visibleRows.every((row) => selected.has(row.id));

  const columns = [
    ...(kind === "orders" || kind === "finance"
      ? [{
          key: "select",
          header: <input type="checkbox" aria-label="Select all visible rows" checked={allSelected} onClick={(event) => event.stopPropagation()} onChange={(event) => setSelected(event.target.checked ? new Set(visibleRows.map((row) => row.id)) : new Set())} />,
          render: (row: OrderQueueItem) => <input type="checkbox" aria-label={`Select ${row.external_order_ref}`} checked={selected.has(row.id)} onClick={(event) => event.stopPropagation()} onChange={(event) => {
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
    <div className={`route-stack ${kind === "orders" ? "orders-workspace" : ""}`} data-route={kind}>
      <PageHeader
        kicker={config.kicker}
        title={config.title}
        copy={config.copy}
        actions={
          <div className="hero-actions">
            {kind === "orders" && hasPermission(user, "order.pack.mark") ? (
              <button className="dub-button dub-button-outline" type="button" onClick={() => setQuickPickOpen((open) => !open)}>
                Quick pick scan
              </button>
            ) : null}
            {kind === "orders" && hasPermission(user, "print_batch.create") ? (
              <button className="dub-button dub-button-primary" type="button" disabled={!selected.size || printMutation.isPending} onClick={() => printMutation.mutate([...selected])}>
                Print selected{selected.size ? ` (${selected.size})` : ""}
              </button>
            ) : null}
            {kind === "orders" || kind === "finance" ? (
              <button className="dub-button dub-button-outline" type="button" disabled={!selectedRows.length} onClick={() => downloadCsv(selectedRows, kind === "finance" ? "cart-titan-finance-review.csv" : "cart-titan-orders.csv")}>
                Export selected{selectedRows.length ? ` (${selectedRows.length})` : ""}
              </button>
            ) : null}
          </div>
        }
      />
      {queueError ? <p className="form-error">{queueError}</p> : null}
      {quickPickOpen ? (
        <section className="drawer drawer-enter quick-pick-drawer">
          <div className="drawer-header">
            <div>
              <p className="eyebrow">Orders</p>
              <h2>Quick pick scan</h2>
              <p className="muted">Scan once to move a ready-to-pack order into picked without opening the full order detail page.</p>
            </div>
            <button className="icon-btn" type="button" onClick={() => setQuickPickOpen(false)} aria-label="Close quick pick">x</button>
          </div>
          <form className="detail-form-grid" onSubmit={(event) => {
            event.preventDefault();
            setQueueError("");
            const form = new FormData(event.currentTarget);
            const orderOperationId = String(form.get("order_operation_id") || "").trim();
            if (!orderOperationId) {
              setQueueError("Scan or enter a Cart Titan order operation ID first.");
              return;
            }
            quickPickMutation.mutate(orderOperationId);
            event.currentTarget.reset();
          }}>
            <label className="detail-form-span">Cart Titan order ID<input name="order_operation_id" placeholder="Paste or scan Cart Titan order UUID" autoComplete="off" autoFocus /></label>
            <button className="dub-button dub-button-primary" type="submit" disabled={quickPickMutation.isPending}>Mark picked</button>
          </form>
          {quickPickFeedback ? <p className="muted">{quickPickFeedback}</p> : null}
        </section>
      ) : null}
      {kind === "orders" ? (
        <section className="orders-metric-grid">
          <MetricCard label="Needs printing" value={bucketCount(query.data, "needs_printing")} note="Start here" />
          <MetricCard label="Ready to pack" value={bucketCount(query.data, "ready_to_pack")} note="Waiting for packing" />
          <MetricCard label="Ready for handover" value={bucketCount(query.data, "ready")} note="Send to logistics" />
          <MetricCard label="Need help" value={bucketCount(query.data, "needs_resolution")} note="No blocked orders" />
        </section>
      ) : null}
      {query.isLoading ? <LoadingState label={`Loading ${config.title.toLowerCase()}`} /> : null}
      {query.isError ? <ErrorState message={query.error.message} onRetry={() => void query.refetch()} /> : null}
      {query.data ? (
        <>
          <section className="queue-layout">
            <QueueRail
              buckets={query.data.buckets}
              activeBucket={bucket}
              onBucketChange={(nextBucket) => {
                setSelected(new Set());
                setRouteState({ bucket: nextBucket, offset: 0 });
              }}
            />
            <div className="table-stack order-queue-main">
              <div className="queue-controls">
                <form className="search-card" onSubmit={(event) => {
                  event.preventDefault();
                  const form = new FormData(event.currentTarget);
                  setRouteState({ search: String(form.get("search") || ""), offset: 0 });
                }}>
                  <input name="search" defaultValue={search} placeholder={kind === "logistics" ? "Search delivery, customer, route, or channel" : kind === "finance" ? "Search order, customer, or payment reference" : "Search order, customer, channel, or route"} />
                  <button className="dub-button dub-button-outline" type="submit">Search</button>
                </form>
                {query.data.fulfillment_filters?.length ? (
                  <div className="fulfillment-filter-row">
                    {query.data.fulfillment_filters.map((filter) => (
                      <button
                        key={filter.key}
                        className={`fulfillment-filter-pill ${fulfillment === filter.key ? "active" : ""}`}
                        type="button"
                        onClick={() => setRouteState({ fulfillment: filter.key, offset: 0 })}
                      >
                        {filter.label || titleCase(filter.key)}
                      </button>
                    ))}
                  </div>
                ) : null}
                {kind !== "finance" && query.data.service_level_filters?.length ? (
                  <div className="fulfillment-filter-row">
                    <button className={`fulfillment-filter-pill ${!serviceLevel ? "active" : ""}`} type="button" onClick={() => setRouteState({ service_level: null, offset: 0 })}>
                      All service levels
                    </button>
                    {query.data.service_level_filters.map((filter) => (
                      <button
                        key={filter.key}
                        className={`fulfillment-filter-pill ${serviceLevel === filter.key ? "active" : ""}`}
                        type="button"
                        onClick={() => setRouteState({ service_level: filter.key, offset: 0 })}
                      >
                        {filter.label || titleCase(filter.key)}
                      </button>
                    ))}
                  </div>
                ) : null}
                <form className="search-card compact-search-card" onSubmit={(event) => {
                  event.preventDefault();
                  const form = new FormData(event.currentTarget);
                  setRouteState({
                    date_from: String(form.get("date_from") || ""),
                    date_to: String(form.get("date_to") || ""),
                    offset: 0,
                  });
                }}>
                  <input name="date_from" type="date" defaultValue={dateFrom} aria-label="From" />
                  <input name="date_to" type="date" defaultValue={dateTo} aria-label="To" />
                  <button className="dub-button dub-button-outline" type="submit">Apply dates</button>
                  {dateFrom || dateTo ? <button className="dub-button dub-button-outline" type="button" onClick={() => setRouteState({ date_from: null, date_to: null, offset: 0 })}>Clear</button> : null}
                </form>
              </div>
              <DataTable
                rows={visibleRows}
                columns={columns}
                emptyTitle="No orders in this bucket"
                onRowClick={(row) => navigate(`${routePath(kind)}/${row.id}`)}
              />
              <div className="table-pagination">
                <span className="dub-mono">Rows {query.data.total === 0 ? 0 : query.data.offset + 1}-{Math.min(query.data.offset + query.data.limit, query.data.total)} of {query.data.total}</span>
                <div className="table-pagination-actions">
                  <button className="icon-btn table-page-btn" type="button" aria-label="Previous page" disabled={offset <= 0} onClick={() => setRouteState({ offset: Math.max(0, offset - limit) })}>‹</button>
                  <button className="icon-btn table-page-btn" type="button" aria-label="Next page" disabled={offset + limit >= query.data.total} onClick={() => setRouteState({ offset: offset + limit })}>›</button>
                </div>
              </div>
            </div>
          </section>
        </>
      ) : null}
    </div>
  );
};

const MetricCard = ({ label, value, note }: { label: string; value: number; note: string }) => (
  <article className="dub-card orders-metric-card">
    <p className="dub-card-label">{label}</p>
    <strong>{value.toLocaleString("en-NG")}</strong>
    <span>{note}</span>
  </article>
);
