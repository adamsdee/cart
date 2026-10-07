import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, postJson } from "../../shared/api/client";
import type { FulfillmentFilter, OrderQueueItem, QueueResponse, ServiceLevelFilter } from "../../shared/api/types";
import { money, dateTime, titleCase } from "../../shared/formatting/format";
import { PageHeader } from "../../shared/ui/PageHeader";
import { QueueRail } from "../../shared/ui/QueueRail";
import { DataTable } from "../../shared/ui/DataTable";
import { ErrorState, LoadingState } from "../../shared/ui/StateViews";
import { hasPermission } from "../../app/access";
import { useAuth } from "../../shared/auth/AuthContext";
import { getPrintBlockReason, openPackingSlipPdf, type PackingSlipFormat } from "../../shared/orders/packingSlips";
import { CloseableDetails, closeContainingDetails } from "../../shared/ui/CloseableDetails";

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

type QueueFilterOption = FulfillmentFilter | ServiceLevelFilter;
type BatchAction = {
  label: string;
  disabled?: boolean;
  onRun: (target: HTMLElement) => void;
};

const WORK_FILTERS: QueueFilterOption[] = [
  { key: "all_work", label: "Everyone", count: undefined },
  { key: "my_work", label: "Me", count: undefined },
];

const statusLabels: Record<string, string> = {
  cancelled_complete: "Cancelled",
  refunded_complete: "Refunded",
  returned_complete: "Returned",
  pickup_completed: "Pickup completed",
};

const statusLabel = (status: string) => statusLabels[status] || titleCase(status);

const allRowsHaveStatus = (rows: OrderQueueItem[], status: string) => rows.length > 0 && rows.every((row) => row.current_status === status);

const errorMessage = (reason: unknown) => {
  if (reason instanceof Error) return reason.message;
  return String(reason || "Request failed");
};

const selectedFilterValues = (value: string) =>
  value
    .split(",")
    .map((item) => item.trim().toLowerCase())
    .filter((item) => item && item !== "all");

const toggleFilterValue = (current: string, key: string) => {
  const selected = new Set(selectedFilterValues(current));
  if (selected.has(key)) selected.delete(key);
  else selected.add(key);
  return [...selected].join(",");
};

const filterSummary = (label: string, selected: string[], filters: QueueFilterOption[]) => {
  if (!selected.length) return `${label}: All`;
  const lookup = new Map(filters.map((filter) => [filter.key, filter.label || titleCase(filter.key)]));
  const names = selected.map((key) => lookup.get(key) || titleCase(key));
  if (names.length <= 2) return `${label}: ${names.join(", ")}`;
  return `${label}: ${names.slice(0, 2).join(", ")} +${names.length - 2}`;
};

const FilterDropdown = ({
  label,
  value,
  filters,
  onChange,
}: {
  label: string;
  value: string;
  filters: QueueFilterOption[];
  onChange: (next: string) => void;
}) => {
  const selected = selectedFilterValues(value);
  const options = filters.filter((filter) => filter.key !== "all" && filter.key !== "all_work");
  const allOption = filters.find((filter) => filter.key === "all" || filter.key === "all_work");
  const allCount = allOption?.count;
  const allLabel = allOption?.label || "All";

  if (!options.length) return null;

  return (
    <CloseableDetails className="filter-dropdown">
      <summary>
        <span>{selected.length ? filterSummary(label, selected, options) : `${label}: ${allLabel}`}</span>
        {selected.length ? <strong>{selected.length}</strong> : null}
      </summary>
      <div className="filter-dropdown-menu">
        <button className={`filter-dropdown-option ${selected.length ? "" : "active"}`} type="button" onClick={() => onChange("")}>
          <span>{allLabel}</span>
          {typeof allCount === "number" ? <strong>{allCount.toLocaleString("en-NG")}</strong> : null}
        </button>
        {options.map((filter) => {
          const checked = selected.includes(filter.key);
          return (
            <label key={filter.key} className={`filter-dropdown-option ${checked ? "active" : ""}`}>
              <input type="checkbox" checked={checked} onChange={() => onChange(toggleFilterValue(value, filter.key))} />
              <span>{filter.label || titleCase(filter.key)}</span>
              {typeof filter.count === "number" ? <strong>{filter.count.toLocaleString("en-NG")}</strong> : null}
            </label>
          );
        })}
      </div>
    </CloseableDetails>
  );
};

const DateFilterDropdown = ({
  dateFrom,
  dateTo,
  onApply,
  onClear,
}: {
  dateFrom: string;
  dateTo: string;
  onApply: (dateFrom: string, dateTo: string) => void;
  onClear: () => void;
}) => {
  const isActive = Boolean(dateFrom || dateTo);
  return (
    <CloseableDetails className="filter-dropdown date-dropdown">
      <summary>
        <span>{isActive ? "Date: Set" : "Date: All"}</span>
        {isActive ? <strong>Set</strong> : null}
      </summary>
      <form className="filter-dropdown-menu date-dropdown-menu" onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        onApply(String(form.get("date_from") || ""), String(form.get("date_to") || ""));
        closeContainingDetails(event.currentTarget);
      }}>
        <input name="date_from" type="date" defaultValue={dateFrom} aria-label="From" />
        <input name="date_to" type="date" defaultValue={dateTo} aria-label="To" />
        <button className="dub-button dub-button-outline" type="submit">Apply</button>
        {isActive ? <button className="dub-button dub-button-outline" type="button" onClick={(event) => { onClear(); closeContainingDetails(event.currentTarget); }}>Clear</button> : null}
      </form>
    </CloseableDetails>
  );
};

const BatchMoreActionsDropdown = ({
  rows,
  actions,
  onClear,
}: {
  rows: OrderQueueItem[];
  actions: BatchAction[];
  onClear: () => void;
}) => {
  if (!rows.length || !actions.length) return null;

  return (
    <CloseableDetails className="filter-dropdown">
      <summary>
        <span>More actions</span>
        <strong>{rows.length.toLocaleString("en-NG")}</strong>
      </summary>
      <div className="filter-dropdown-menu">
        <p className="filter-dropdown-empty">{rows.length.toLocaleString("en-NG")} selected</p>
        {actions.map((action) => (
          <button key={action.label} className="filter-dropdown-option" type="button" disabled={action.disabled} onClick={(event) => action.onRun(event.currentTarget)}>
            <span>{action.label}</span>
          </button>
        ))}
        <button className="filter-dropdown-option" type="button" onClick={(event) => { onClear(); closeContainingDetails(event.currentTarget); }}>
          <span>Clear selection</span>
        </button>
      </div>
    </CloseableDetails>
  );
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
  const routeFilter = params.get("route_filter") || "";
  const ownerFilter = params.get("owner_filter") || "";
  const dateFrom = params.get("date_from") || "";
  const dateTo = params.get("date_to") || "";
  const limit = Number(params.get("limit") || 100);
  const offset = Number(params.get("offset") || 0);
  const [quickPickOpen, setQuickPickOpen] = useState(false);
  const [quickPickFeedback, setQuickPickFeedback] = useState("");
  const [queueError, setQueueError] = useState("");
  const [searchDraft, setSearchDraft] = useState(search);
  const lastQueueDataRef = useRef<QueueResponse | null>(null);

  const setRouteState = (next: Record<string, string | number | null>) => {
    const updated = new URLSearchParams(params);
    Object.entries(next).forEach(([key, value]) => {
      if (value === null || value === "") updated.delete(key);
      else updated.set(key, String(value));
    });
    setParams(updated);
  };

  const query = useQuery({
    queryKey: [config.queryKey, bucket, search, fulfillment, serviceLevel, routeFilter, ownerFilter, dateFrom, dateTo, limit, offset],
    queryFn: () => {
      const requestParams = new URLSearchParams({ bucket, limit: String(limit), offset: String(offset) });
      if (search) requestParams.set("search", search);
      if (fulfillment) requestParams.set("fulfillment", fulfillment);
      if (serviceLevel) requestParams.set("service_level", serviceLevel);
      if (routeFilter) requestParams.set("route_filter", routeFilter);
      if (ownerFilter) requestParams.set("owner_filter", ownerFilter);
      if (dateFrom) requestParams.set("date_from", dateFrom);
      if (dateTo) requestParams.set("date_to", dateTo);
      return api<QueueResponse>(`${config.endpoint}?${requestParams.toString()}`);
    },
    placeholderData: (previousData) => previousData,
  });

  useEffect(() => {
    setSearchDraft(search);
  }, [search]);

  useEffect(() => {
    const nextSearch = searchDraft.trim();
    if (nextSearch === search) return;
    const timeoutId = window.setTimeout(() => {
      const updated = new URLSearchParams(params);
      if (nextSearch) updated.set("search", nextSearch);
      else updated.delete("search");
      updated.set("offset", "0");
      setParams(updated, { replace: true });
    }, 300);
    return () => window.clearTimeout(timeoutId);
  }, [params, search, searchDraft, setParams]);

  const printMutation = useMutation({
    mutationFn: async ({ ids, packingSlipFormat = "letter" }: { ids: string[]; packingSlipFormat?: PackingSlipFormat }) => {
      const blocked = ids
        .map((id) => visibleRows.find((row) => row.id === id))
        .map((order) => ({ order, reason: getPrintBlockReason(order) }))
        .find((item) => item.reason);
      if (blocked) {
        throw new Error(`${blocked.order?.external_order_ref || "Order"} cannot be printed: ${blocked.reason}`);
      }
      await openPackingSlipPdf(
        ids,
        ids.length === 1 ? "Single slip printed" : "Batch printed from Cart Titan",
        packingSlipFormat,
      );
    },
    onSuccess: async () => {
      setSelected(new Set());
      await queryClient.invalidateQueries({ queryKey: [config.queryKey] });
    },
    onError: (error) => setQueueError(error.message),
  });

  const batchWorkflowMutation = useMutation({
    mutationFn: async ({ rows, action }: { rows: OrderQueueItem[]; action: "picked" | "ready" | "rework" | "pickup_ready" | "pickup_arrival" | "pickup_complete" | "handover" }) => {
      const requests = rows.map((row) => {
        return (async () => {
          try {
            if (action === "picked") return await postJson(`/orders/${row.id}/mark-picked`, { note: "Marked picked from batch action" });
            if (action === "ready") return await postJson(`/orders/${row.id}/mark-ready`, { qc_note: "QC passed from batch action" });
            if (action === "rework") return await postJson(`/orders/${row.id}/return-for-rework`, { qc_note: "Returned for packing correction from batch action" });
            if (action === "pickup_ready") return await postJson(`/deliveries/${row.id}/pickup-notification`, { note: "Pickup ready notification requested from batch action" });
            if (action === "pickup_arrival") return await postJson(`/deliveries/${row.id}/pickup-arrival`, { note: "Pickup arrived at location from batch action" });
            if (action === "pickup_complete") return await postJson(`/deliveries/${row.id}/pickup-complete`, { note: "Pickup completed from batch action" });
            return await postJson(`/deliveries/${row.id}/handover`, {
              handover_mode: "provider_dispatch",
              handover_party_type: "provider",
              handover_party_ref: row.latest_provider_code || "provider",
              note: "Provider handover recorded from batch action",
            });
          } catch (error) {
            throw new Error(`${row.external_order_ref}: ${errorMessage(error)}`);
          }
        });
      });
      const results = await Promise.allSettled(requests);
      const failed = results.filter((result) => result.status === "rejected");
      if (failed.length) {
        const details = failed
          .slice(0, 3)
          .map((result) => errorMessage((result as PromiseRejectedResult).reason))
          .join(" · ");
        const suffix = failed.length > 3 ? ` · +${failed.length - 3} more` : "";
        throw new Error(`${failed.length} of ${rows.length} selected action${rows.length === 1 ? "" : "s"} failed: ${details}${suffix}`);
      }
    },
    onSuccess: async () => {
      setSelected(new Set());
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [config.queryKey] }),
        queryClient.invalidateQueries({ queryKey: ["orders"] }),
        queryClient.invalidateQueries({ queryKey: ["deliveries"] }),
      ]);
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

  if (query.data) lastQueueDataRef.current = query.data;

  const queueData = query.data || lastQueueDataRef.current;
  const isQueueRefreshing = query.isFetching && Boolean(queueData);
  const visibleRows = queueData?.items || [];
  const selectedRows = useMemo(() => visibleRows.filter((row) => selected.has(row.id)), [selected, visibleRows]);
  const allSelected = visibleRows.length > 0 && visibleRows.every((row) => selected.has(row.id));
  const batchActions = useMemo<BatchAction[]>(() => {
    const disabled = printMutation.isPending || batchWorkflowMutation.isPending;
    const runWorkflow = (action: "picked" | "ready" | "rework" | "pickup_ready" | "pickup_arrival" | "pickup_complete" | "handover", target: HTMLElement) => {
      closeContainingDetails(target);
      batchWorkflowMutation.mutate({ rows: selectedRows, action });
    };
    const actions: BatchAction[] = [];
    if (kind === "orders" && hasPermission(user, "print_batch.create")) {
      actions.push({
        label: "Print selected",
        disabled,
        onRun: (target) => {
          closeContainingDetails(target);
          printMutation.mutate({ ids: selectedRows.map((row) => row.id) });
        },
      });
      actions.push({
        label: "Print 4x6 labels",
        disabled,
        onRun: (target) => {
          closeContainingDetails(target);
          printMutation.mutate({
            ids: selectedRows.map((row) => row.id),
            packingSlipFormat: "thermal_4x6",
          });
        },
      });
    }
    const allReadyToPack = allRowsHaveStatus(selectedRows, "ready_to_pack");
    const allPicked = allRowsHaveStatus(selectedRows, "picked");
    if (kind === "orders" && hasPermission(user, "order.pack.mark") && allReadyToPack) {
      actions.push({ label: "Mark picked", disabled, onRun: (target) => runWorkflow("picked", target) });
    }
    if (kind === "orders" && hasPermission(user, "qc.perform") && allPicked) {
      actions.push({ label: "QC passed", disabled, onRun: (target) => runWorkflow("ready", target) });
      actions.push({ label: "Return for rework", disabled, onRun: (target) => runWorkflow("rework", target) });
    }
    if (kind === "logistics" && hasPermission(user, "pickup.notification.send")) {
      actions.push({ label: "Send pickup ready", disabled, onRun: (target) => runWorkflow("pickup_ready", target) });
    }
    if (kind === "logistics" && hasPermission(user, "handover.record")) {
      actions.push({ label: "Record pickup arrival", disabled, onRun: (target) => runWorkflow("pickup_arrival", target) });
      actions.push({ label: "Record provider handover", disabled, onRun: (target) => runWorkflow("handover", target) });
    }
    if (kind === "logistics" && hasPermission(user, "pickup.collection.record")) {
      actions.push({ label: "Complete pickup", disabled, onRun: (target) => runWorkflow("pickup_complete", target) });
    }
    return actions;
  }, [batchWorkflowMutation, kind, printMutation, queryClient, selectedRows, user]);

  const columns = [
    ...(kind === "orders" || kind === "finance" || kind === "logistics"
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
    { key: "status", header: "Status", render: (row: OrderQueueItem) => <span className="status-chip">{statusLabel(row.current_status)}</span> },
    { key: "fulfillment", header: "Fulfillment", render: (row: OrderQueueItem) => row.fulfillment_option_label || row.fulfillment_label || titleCase(row.route_code) },
    ...(kind === "finance"
      ? [{ key: "payment", header: "Payment", render: (row: OrderQueueItem) => `${titleCase(row.payment_state)}${row.verification_status ? ` / ${titleCase(row.verification_status)}` : ""}` }]
      : []),
    { key: "total", header: "Total", render: (row: OrderQueueItem) => money(row.order_total_amount) },
    { key: "latest", header: "Latest event", render: (row: OrderQueueItem) => dateTime(row.latest_operational_event_at) },
  ];

  return (
    <div className={`route-stack queue-workspace ${kind === "orders" ? "orders-workspace" : ""}`} data-route={kind}>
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
            {kind === "orders" || kind === "finance" || kind === "logistics" ? (
              <button className="dub-button dub-button-outline" type="button" disabled={!selectedRows.length} onClick={() => downloadCsv(selectedRows, kind === "finance" ? "cart-titan-finance-review.csv" : kind === "logistics" ? "cart-titan-logistics.csv" : "cart-titan-orders.csv")}>
                Export selected{selectedRows.length ? ` (${selectedRows.length})` : ""}
              </button>
            ) : null}
            <BatchMoreActionsDropdown
              rows={selectedRows}
              actions={batchActions}
              onClear={() => setSelected(new Set())}
            />
          </div>
        }
      />
      {queueError ? <p className="form-error">{queueError}</p> : null}
      {quickPickOpen ? (
        <section className="drawer drawer-enter quick-pick-drawer">
          <div className="quick-pick-header">
            <div>
              <p className="dub-card-label">Orders</p>
              <h2 className="dub-heading-sm">Quick pick scan</h2>
              <p className="quick-pick-copy">Scan or paste a Cart Titan order ID to mark the order as picked.</p>
            </div>
            <button className="icon-btn quick-pick-close" type="button" onClick={() => setQuickPickOpen(false)} aria-label="Close quick pick">×</button>
          </div>
          <form className="quick-pick-form" onSubmit={(event) => {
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
            <label>Cart Titan order ID<input name="order_operation_id" placeholder="Paste or scan Cart Titan order UUID" autoComplete="off" autoFocus /></label>
            <button className="dub-button dub-button-primary" type="submit" disabled={quickPickMutation.isPending}>Mark picked</button>
          </form>
          {quickPickFeedback ? <p className="quick-pick-feedback">{quickPickFeedback}</p> : null}
        </section>
      ) : null}
      {query.isLoading && !queueData ? <LoadingState label={`Loading ${config.title.toLowerCase()}`} /> : null}
      {query.isError ? <ErrorState message={query.error.message} onRetry={() => void query.refetch()} /> : null}
      {queueData ? (
        <>
          <section className="queue-layout">
            <QueueRail
              buckets={queueData.buckets}
              activeBucket={bucket}
              onBucketChange={(nextBucket) => {
                setSelected(new Set());
                setRouteState({ bucket: nextBucket, offset: 0 });
              }}
            />
            <div className="table-stack order-queue-main">
              <div className="queue-controls">
                <div className="search-card queue-search-card">
                  <input
                    type="search"
                    value={searchDraft}
                    onChange={(event) => setSearchDraft(event.target.value)}
                    placeholder={
                      kind === "logistics"
                        ? "Search delivery, customer, route, or channel"
                        : kind === "finance"
                          ? "Search order, customer, or payment reference"
                          : "Search order, customer, channel, or route"
                    }
                    aria-label={`Search ${config.title.toLowerCase()}`}
                  />
                </div>
                <FilterDropdown
                  label="Work"
                  value={ownerFilter}
                  filters={WORK_FILTERS}
                  onChange={(next) => setRouteState({ owner_filter: next, offset: 0 })}
                />
                <FilterDropdown
                  label="Fulfillment"
                  value={fulfillment}
                  filters={queueData.fulfillment_filters || []}
                  onChange={(next) => setRouteState({ fulfillment: next, offset: 0 })}
                />
                {kind !== "finance" ? (
                  <FilterDropdown
                    label="Service"
                    value={serviceLevel}
                    filters={queueData.service_level_filters || []}
                    onChange={(next) => setRouteState({ service_level: next, offset: 0 })}
                  />
                ) : null}
                {kind !== "finance" ? (
                  <FilterDropdown
                    label="Route/zone"
                    value={routeFilter}
                    filters={queueData.route_filters || []}
                    onChange={(next) => setRouteState({ route_filter: next, offset: 0 })}
                  />
                ) : null}
                <DateFilterDropdown
                  dateFrom={dateFrom}
                  dateTo={dateTo}
                  onApply={(nextDateFrom, nextDateTo) => setRouteState({ date_from: nextDateFrom, date_to: nextDateTo, offset: 0 })}
                  onClear={() => setRouteState({ date_from: null, date_to: null, offset: 0 })}
                />
              </div>
              <DataTable
                rows={isQueueRefreshing ? [] : visibleRows}
                columns={columns}
                emptyTitle="No orders in this bucket"
                isRefreshing={isQueueRefreshing}
                onRowClick={(row) => navigate(`${routePath(kind)}/${row.id}`)}
              />
              <div className="table-pagination">
                <span className="dub-mono">Rows {queueData.total === 0 ? 0 : queueData.offset + 1}-{Math.min(queueData.offset + queueData.limit, queueData.total)} of {queueData.total}</span>
                <div className="table-pagination-actions">
                  <button className="icon-btn table-page-btn" type="button" aria-label="Previous page" disabled={offset <= 0} onClick={() => setRouteState({ offset: Math.max(0, offset - limit) })}>‹</button>
                  <button className="icon-btn table-page-btn" type="button" aria-label="Next page" disabled={offset + limit >= queueData.total} onClick={() => setRouteState({ offset: offset + limit })}>›</button>
                </div>
              </div>
            </div>
          </section>
        </>
      ) : null}
    </div>
  );
};
