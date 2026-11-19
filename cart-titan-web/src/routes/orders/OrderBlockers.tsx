import { useQuery } from "@tanstack/react-query";
import { api } from "../../shared/api/client";
import type { OrderSourceTruth } from "../../shared/api/types";
import { dateTime, titleCase } from "../../shared/formatting/format";
import { ErrorState } from "../../shared/ui/StateViews";

export type BlockerSnapshot = {
  checked_at: string; operational_status: string; payment_state: string;
  blockers: Array<{ code: string; reason: string; owner: string; next_action: string; section: string; recorded_at: string }>;
  actions: Record<string, { allowed: boolean; reason: string | null; permission: string }>;
};
const labels: Record<string, string> = { print: "Print / reprint", picked: "Mark picked", ready: "Pass QC", rework: "Return for rework", assign: "Assign provider", handover: "Hand over", delivered: "Mark delivered", pickup_arrival: "Record pickup arrival", locker_deposit: "Record locker deposit", pickup_ready: "Notify pickup ready", pickup_complete: "Complete pickup" };

export function OrderBlockers({ orderId, version, source }: { orderId: string; version: number; source?: OrderSourceTruth }) {
  const query = useQuery({ queryKey: ["orders", orderId, "blockers", version], queryFn: () => api<BlockerSnapshot>(`/orders/${orderId}/blockers`) });
  const data = query.data;
  return <section className="order-detail-card ct-order-blockers" aria-label="Order blockers">
    <h3>What needs attention</h3>
    {query.isError ? <ErrorState message="Could not check this order’s blockers." onRetry={() => void query.refetch()} /> : !data?.blockers || !data.actions ? <p>Checking current blockers…</p> : <>
      <p>Workflow: <strong>{titleCase(data.operational_status)}</strong> · Payment: <strong>{titleCase(data.payment_state)}</strong></p>
      <p className="ct-blocker-meta">{source?.status === "available" ? <>Source: {source.source_status ? titleCase(source.source_status) : "Status not supplied"} · Source last changed: {source.source_modified_at ? dateTime(source.source_modified_at) : "Not supplied"}</> : "Current source evidence is unavailable; the saved Cart checks still apply."}</p>
      {data.blockers.length ? data.blockers.map(row => <div className="ct-detail-note ct-blocker-hold" key={row.code}>
        <strong>{row.reason}</strong><span>Next owner: {row.owner}</span><span>{row.next_action}</span>
        <span className="ct-blocker-meta">Evidence as of: {dateTime(row.recorded_at)}</span><a href={`#${row.section}`}>{row.section === "sec-audit" ? "View order history" : `View ${row.section.replace("sec-", "")} evidence`}</a>
      </div>) : <p>No current hold was found. The action checks below still apply.</p>}
      <details><summary>Action checks</summary><p className="ct-blocker-meta">A later workflow step or role restriction is not an additional business hold.</p>
        {Object.entries(data.actions).map(([key, action]) => <div className="ct-blocker-action" key={key}><strong>{labels[key] || titleCase(key)}</strong><span>{action.allowed ? "Available" : action.reason}</span></div>)}
      </details><p className="ct-blocker-meta">Checked: {dateTime(data.checked_at)}. Source status alone does not confirm delivery or collection.</p>
    </>}
  </section>;
}
