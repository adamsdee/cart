import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { hasPermission } from "../../app/access";
import { api } from "../../shared/api/client";
import { useAuth } from "../../shared/auth/AuthContext";
import type { OrderQueueItem, OverviewResponse, ProductivitySummary, QueueResponse } from "../../shared/api/types";
import { dateTime, money, titleCase } from "../../shared/formatting/format";
import { PageHeader } from "../../shared/ui/PageHeader";
import { ErrorState, LoadingState } from "../../shared/ui/StateViews";

const today = () => new Date().toISOString().slice(0, 10);

const metricValue = (value: unknown) => Number(value || 0).toLocaleString("en-NG");

const bucketHref = (base: string, bucket: string) => `${base}?bucket=${bucket}`;
const pathHref = (key: string) => `/orders?route_filter=${encodeURIComponent(key)}`;

export const OverviewPage = () => {
  const { user } = useAuth();
  const canReadProductivity = hasPermission(user, "productivity.read");
  const [activityPage, setActivityPage] = useState(0);
  const overviewQuery = useQuery({
    queryKey: ["overview"],
    queryFn: () => api<OverviewResponse>("/overview"),
    placeholderData: (previousData) => previousData,
    staleTime: 15_000,
  });
  const orderPreviewQuery = useQuery({
    queryKey: ["orders", "preview"],
    queryFn: () => api<QueueResponse>("/orders?bucket=needs_printing&limit=6"),
    placeholderData: (previousData) => previousData,
    staleTime: 15_000,
  });
  const deliveryPreviewQuery = useQuery({
    queryKey: ["deliveries", "preview"],
    queryFn: () => api<QueueResponse>("/deliveries?bucket=ready&limit=6"),
    placeholderData: (previousData) => previousData,
    staleTime: 15_000,
  });
  const productivityDate = today();
  const productivityQuery = useQuery({
    queryKey: ["productivity", "overview-summary", productivityDate],
    queryFn: () => api<ProductivitySummary>(`/productivity/summary?${new URLSearchParams({ start_date: productivityDate, end_date: productivityDate }).toString()}`),
    enabled: canReadProductivity,
    placeholderData: (previousData) => previousData,
    staleTime: 15_000,
  });

  if (overviewQuery.isLoading) return <LoadingState label="Loading overview" />;
  if (overviewQuery.isError) return <ErrorState message={overviewQuery.error.message} onRetry={() => void overviewQuery.refetch()} />;

  const overview = overviewQuery.data;
  const needsPrinting = orderPreviewQuery.data?.total || 0;
  const overdueTotal = overview?.overdue_summary?.total || 0;
  const routeBreakdown = overview?.route_breakdown?.items || [];
  const latestActivity = [...(orderPreviewQuery.data?.items || []), ...(deliveryPreviewQuery.data?.items || [])]
    .sort((left, right) => new Date(right.latest_operational_event_at).getTime() - new Date(left.latest_operational_event_at).getTime())
    .slice(0, 12);
  const activityPageSize = 4;
  const activityPageCount = Math.max(1, Math.ceil(latestActivity.length / activityPageSize));
  const safeActivityPage = Math.min(activityPage, activityPageCount - 1);

  const systemState = overviewQuery.isError || orderPreviewQuery.isError || deliveryPreviewQuery.isError ? "Needs review" : overdueTotal > 0 ? "Watchlist" : "Running well";
  const systemNote = overdueTotal > 0 ? `${metricValue(overdueTotal)} overdue item${overdueTotal === 1 ? "" : "s"} active` : "No active overdue issue";
  const isRefreshing =
    (overviewQuery.isFetching && !overviewQuery.isLoading) ||
    (orderPreviewQuery.isFetching && !orderPreviewQuery.isLoading) ||
    (deliveryPreviewQuery.isFetching && !deliveryPreviewQuery.isLoading) ||
    (productivityQuery.isFetching && !productivityQuery.isLoading);

  const topMetrics = [
    { label: "Ready to pack", value: overview?.ready_to_pack || 0, note: "Orders waiting for packing", href: bucketHref("/orders", "ready_to_pack") },
    { label: "Ready to dispatch", value: overview?.ready || 0, note: "Can move to logistics now", href: bucketHref("/logistics", "ready") },
    { label: "Needs attention", value: overview?.needs_attention || 0, note: "Blocked or needs follow-up", href: bucketHref("/orders", "needs_resolution") },
  ];

  return (
    <div className="route-stack overview-workspace" data-route="overview">
      <PageHeader
        kicker="Today"
        title="Operations overview"
        copy="See what needs attention now, how the team is moving orders, and what changed recently."
        actions={
          <div className="hero-actions">
            {isRefreshing ? <span className="muted overview-refreshing">Refreshing...</span> : null}
            <button
              className="dub-button dub-button-outline"
              type="button"
              onClick={() =>
                void Promise.all([
                  overviewQuery.refetch(),
                  orderPreviewQuery.refetch(),
                  deliveryPreviewQuery.refetch(),
                  ...(canReadProductivity ? [productivityQuery.refetch()] : []),
                ])
              }
            >
              Refresh
            </button>
          </div>
        }
      />

      <section className="overview-metric-grid">
        {topMetrics.map((metric) => (
          <Link key={metric.label} className="dub-card overview-metric-card" to={metric.href}>
            <p className="dub-card-label">{metric.label}</p>
            <strong>{metricValue(metric.value)}</strong>
            <span>{metric.note}</span>
          </Link>
        ))}
        <article className="dub-card overview-metric-card">
          <p className="dub-card-label">System overview</p>
          <strong className="overview-system-state">{systemState}</strong>
          <span>{systemNote}</span>
        </article>
      </section>

      <section className="overview-main-grid">
        <div className="overview-left-stack">
          <LiveActivity
            items={latestActivity}
            loading={orderPreviewQuery.isLoading || deliveryPreviewQuery.isLoading}
            page={safeActivityPage}
            pageSize={activityPageSize}
            onPageChange={setActivityPage}
          />
          <Scorecard query={productivityQuery} canRead={canReadProductivity} />
        </div>
        <section className="dub-card overview-work-card">
          <div className="dub-card-head">
            <div>
              <p className="dub-card-label">Work queues</p>
              <h2 className="dub-heading-sm">Today by lane</h2>
            </div>
          </div>
          <div className="overview-breakdown-stack">
            <BreakdownCard
              title="Order processing"
              tone="blue"
              rows={[
                ["Needs printing", needsPrinting, bucketHref("/orders", "needs_printing")],
                ["Ready to pack", overview?.ready_to_pack || 0, bucketHref("/orders", "ready_to_pack")],
                ["Picked", overview?.picked || 0, bucketHref("/orders", "picked")],
              ]}
            />
            <BreakdownCard
              title="Logistics"
              tone="purple"
              rows={[
                ["Ready", overview?.ready || 0, bucketHref("/logistics", "ready")],
                ["In progress", overview?.in_progress || 0, bucketHref("/logistics", "in_progress")],
                ["Needs attention", overview?.needs_attention || 0, bucketHref("/logistics", "needs_attention")],
              ]}
            />
            <BreakdownCard
              title="Delivery coverage"
              tone="blue"
              rows={[
                ["Mainland", breakdownValue(routeBreakdown, "lagos_mainland"), pathHref("lagos_mainland")],
                ["Island", breakdownValue(routeBreakdown, "lagos_island"), pathHref("lagos_island")],
                ["Interstate", breakdownValue(routeBreakdown, "interstate"), pathHref("interstate")],
              ]}
            />
            <BreakdownCard
              title="Pickup and lockers"
              tone="purple"
              rows={[
                ["Lekki pickup", breakdownValue(routeBreakdown, "lekki_pickup"), pathHref("lekki_pickup")],
                ["Surulere pickup", breakdownValue(routeBreakdown, "surulere_pickup"), pathHref("surulere_pickup")],
                ["Lekki locker", breakdownValue(routeBreakdown, "lekki_locker"), pathHref("lekki_locker")],
                ["FEZ locker", breakdownValue(routeBreakdown, "fez_locker"), pathHref("fez_locker")],
              ]}
            />
            <BreakdownCard
              title="Customer care"
              tone="orange"
              rows={[
                ["Open follow-ups", overview?.needs_attention || 0, bucketHref("/orders", "needs_resolution")],
                ["Overdue", overdueTotal, "/"],
                ["Comms trace", "Open", "/customer-comms"],
              ]}
            />
          </div>
        </section>
      </section>
    </div>
  );
};

const Scorecard = ({ query, canRead }: { query: ReturnType<typeof useQuery<ProductivitySummary>>; canRead: boolean }) => {
  const actors = (query.data?.teams || [])
    .flatMap((team) => team.actors.map((actor) => ({ ...actor, team_label: team.team_label })))
    .sort((left, right) => right.total_actions - left.total_actions)
    .slice(0, 5);

  return (
    <section className="dub-card overview-scorecard">
      <div className="dub-card-head">
        <div>
          <p className="dub-card-label">Operational scorecard</p>
          <h2 className="dub-heading-sm">Today by team member</h2>
        </div>
        {canRead ? <Link className="dub-button dub-button-outline overview-scorecard-link" to="/productivity">Full scorecard</Link> : null}
      </div>
      {!canRead ? <p className="muted">Productivity access is not enabled for this user.</p> : null}
      {canRead && query.isLoading ? <p className="muted">Loading scorecard</p> : null}
      {canRead && query.isError ? <p className="form-error">{query.error.message}</p> : null}
      {actors.length ? (
        <div className="overview-table-wrap">
          <table className="overview-score-table">
            <thead>
              <tr>
                <th>Team member</th>
                <th>Printed</th>
                <th>Picked</th>
                <th>QC passed</th>
                <th>Handovers</th>
                <th>Total actions</th>
              </tr>
            </thead>
            <tbody>
              {actors.map((actor) => (
                <tr key={`${actor.team_label}-${actor.actor_ref}`}>
                  <td><div className="overview-row-title">{actor.actor_ref}</div><div className="row-subtitle">{actor.team_label}</div></td>
                  <td>{metricCount(actor.metrics, "slips_printed")}</td>
                  <td>{metricCount(actor.metrics, "orders_picked")}</td>
                  <td>{metricCount(actor.metrics, "qc_passed")}</td>
                  <td>{metricCount(actor.metrics, "handovers_recorded")}</td>
                  <td><strong>{metricValue(actor.total_actions)}</strong></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : canRead && !query.isLoading && !query.isError ? (
        <div className="overview-empty-state">
          <strong>No activity yet</strong>
          <span>Team scorecard rows will appear after printing, picking, QC, or handover actions are recorded today.</span>
        </div>
      ) : null}
    </section>
  );
};

const LiveActivity = ({
  items,
  loading,
  page,
  pageSize,
  onPageChange,
}: {
  items: OrderQueueItem[];
  loading: boolean;
  page: number;
  pageSize: number;
  onPageChange: (page: number) => void;
}) => {
  const pageCount = Math.max(1, Math.ceil(items.length / pageSize));
  const visibleItems = items.slice(page * pageSize, page * pageSize + pageSize);

  return (
    <section className="dub-card overview-activity-card">
      <div className="dub-card-head">
        <div>
          <p className="dub-card-label">Live activity</p>
          <h2 className="dub-heading-sm">Latest queue updates</h2>
        </div>
      </div>
      {loading ? <p className="muted">Loading latest movement</p> : null}
      <div className="dub-timeline">
        {visibleItems.map((item) => (
          <Link className="dub-timeline-item overview-activity-row" key={`${item.id}-${item.bucket}`} to={`/${item.bucket === "ready" ? "logistics" : "orders"}/${item.id}`}>
            <span className={`dub-timeline-dot ${activityTone(item.current_status)}`} />
            <span>
              <span className="dub-timeline-title"><strong>{item.external_order_ref}</strong> · {item.customer_name}</span>
              <span className="dub-timeline-meta">{titleCase(item.current_status)} · {dateTime(item.latest_operational_event_at)} · {money(item.order_total_amount)}</span>
            </span>
          </Link>
        ))}
        {!loading && items.length === 0 ? (
          <div className="overview-empty-state">
            <strong>No queue movement yet</strong>
            <span>Recent order and logistics updates will appear here as work moves through the queues.</span>
          </div>
        ) : null}
      </div>
      {items.length > pageSize ? (
        <div className="overview-card-pagination">
          <span className="dub-mono">Page {page + 1} of {pageCount}</span>
          <div className="table-pagination-actions">
            <button className="icon-btn table-page-btn" type="button" aria-label="Previous activity page" disabled={page <= 0} onClick={() => onPageChange(Math.max(0, page - 1))}>‹</button>
            <button className="icon-btn table-page-btn" type="button" aria-label="Next activity page" disabled={page + 1 >= pageCount} onClick={() => onPageChange(Math.min(pageCount - 1, page + 1))}>›</button>
          </div>
        </div>
      ) : null}
    </section>
  );
};

const BreakdownCard = ({ title, tone, rows }: { title: string; tone: "blue" | "purple" | "orange"; rows: Array<[string, number | string, string]> }) => (
  <section className="dub-card overview-breakdown-card">
    <div className="overview-section-title">
      <h2 className="dub-heading-sm">{title}</h2>
      <span className={`status-chip overview-tone-${tone}`}>Today</span>
    </div>
    <div className="detail-list">
      {rows.map(([label, value, href]) => (
        <Link className="detail-list-row" key={label} to={href}>
          <span>{label}</span>
          <strong>{typeof value === "number" ? metricValue(value) : value}</strong>
        </Link>
      ))}
    </div>
  </section>
);

const breakdownValue = (items: NonNullable<OverviewResponse["route_breakdown"]>["items"], key: string) =>
  items?.find((item) => item.key === key)?.count || 0;

const metricCount = (metrics: ProductivitySummary["teams"][number]["actors"][number]["metrics"], metricCode: string) =>
  metricValue(metrics.find((metric) => metric.metric_code === metricCode)?.actual_value || 0);

const activityTone = (status: string) => {
  if (status.includes("resolution") || status.includes("attention") || status.includes("blocked")) return "is-warning";
  if (status.includes("ready") || status.includes("picked") || status.includes("closed")) return "is-success";
  return "is-neutral";
};
