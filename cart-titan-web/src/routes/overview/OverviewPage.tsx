import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../../shared/api/client";
import type { OverviewResponse, QueueResponse } from "../../shared/api/types";
import { dateTime, money, titleCase } from "../../shared/formatting/format";
import { PageHeader } from "../../shared/ui/PageHeader";
import { ErrorState, LoadingState } from "../../shared/ui/StateViews";

export const OverviewPage = () => {
  const overviewQuery = useQuery({
    queryKey: ["overview"],
    queryFn: () => api<OverviewResponse>("/overview"),
  });
  const orderPreviewQuery = useQuery({
    queryKey: ["orders", "preview"],
    queryFn: () => api<QueueResponse>("/orders?bucket=needs_printing&limit=6"),
  });
  const deliveryPreviewQuery = useQuery({
    queryKey: ["deliveries", "preview"],
    queryFn: () => api<QueueResponse>("/deliveries?bucket=ready&limit=6"),
  });

  if (overviewQuery.isLoading) return <LoadingState label="Loading overview" />;
  if (overviewQuery.isError) return <ErrorState message={overviewQuery.error.message} onRetry={() => void overviewQuery.refetch()} />;

  const overview = overviewQuery.data;
  const metrics = [
    ["Ready to pack", overview?.ready_to_pack || 0, "/orders?bucket=ready_to_pack"],
    ["Picked", overview?.picked || 0, "/orders?bucket=picked"],
    ["Ready", overview?.ready || 0, "/logistics?bucket=ready"],
    ["In progress", overview?.in_progress || 0, "/logistics?bucket=in_progress"],
    ["Needs attention", overview?.needs_attention || 0, "/orders?bucket=needs_resolution"],
  ] as const;

  return (
    <div className="route-stack" data-route="overview">
      <PageHeader kicker="Overview" title="Today in Cart Titan" copy="Operational counters, blockers, and queue previews from the live Cart Titan API." />
      <section className="metric-grid">
        {metrics.map(([label, value, href]) => (
          <Link key={label} className="dub-card metric-card" to={href}>
            <p className="dub-card-label">{label}</p>
            <strong>{value.toLocaleString("en-NG")}</strong>
          </Link>
        ))}
      </section>
      <section className="two-column-grid">
        <PreviewCard title="Needs printing" href="/orders?bucket=needs_printing" query={orderPreviewQuery} />
        <PreviewCard title="Ready for logistics" href="/logistics?bucket=ready" query={deliveryPreviewQuery} />
      </section>
      <section className="dub-card">
        <p className="dub-card-label">Overdue</p>
        <h2 className="dub-heading-sm">{overview?.overdue_summary?.total || 0} active overdue items</h2>
        <div className="detail-list">
          {(overview?.overdue_summary?.items || []).map((item) => (
            <div className="detail-list-row" key={`${item.reason_code || item.label}`}>
              <span>{item.label || titleCase(item.reason_code)}</span>
              <strong>{item.count || 0}</strong>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};

const PreviewCard = ({ title, href, query }: { title: string; href: string; query: ReturnType<typeof useQuery<QueueResponse>> }) => (
  <section className="dub-card">
    <div className="dub-card-head">
      <div>
        <p className="dub-card-label">{title}</p>
        <h2 className="dub-heading-sm">{query.data?.total || 0} records</h2>
      </div>
      <Link className="dub-button dub-button-outline" to={href}>Open</Link>
    </div>
    {query.isLoading ? <p className="muted">Loading preview</p> : null}
    {query.isError ? <p className="form-error">{query.error.message}</p> : null}
    <div className="detail-list">
      {(query.data?.items || []).map((row) => (
        <Link className="detail-list-row" key={row.id} to={`${href.split("?")[0]}?bucket=${row.bucket}`}>
          <span>{row.external_order_ref} · {row.customer_name}</span>
          <strong>{money(row.order_total_amount)} · {dateTime(row.latest_operational_event_at)}</strong>
        </Link>
      ))}
    </div>
  </section>
);
