import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { putJson, api } from "../../shared/api/client";
import type { ProductivityKpi, ProductivitySummary } from "../../shared/api/types";
import { percent } from "../../shared/formatting/format";
import { hasPermission } from "../../app/access";
import { useAuth } from "../../shared/auth/AuthContext";
import { PageHeader } from "../../shared/ui/PageHeader";
import { DataTable } from "../../shared/ui/DataTable";
import { ErrorState, LoadingState } from "../../shared/ui/StateViews";

type KpiResponse = {
  metrics: Array<{ team_code: string; team_label: string; metric_code: string; metric_label: string }>;
  kpis: ProductivityKpi[];
};

const today = () => new Date().toISOString().slice(0, 10);

export const ProductivityPage = () => {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [startDate, setStartDate] = useState(today());
  const [endDate, setEndDate] = useState(today());
  const kpisQuery = useQuery({ queryKey: ["productivity", "kpis"], queryFn: () => api<KpiResponse>("/productivity/kpis") });
  const summaryQuery = useQuery({
    queryKey: ["productivity", "summary", startDate, endDate],
    queryFn: () => api<ProductivitySummary>(`/productivity/summary?${new URLSearchParams({ start_date: startDate, end_date: endDate }).toString()}`),
  });
  const updateKpi = useMutation({
    mutationFn: (payload: ProductivityKpi) =>
      putJson(`/productivity/kpis/${payload.team_code}/${payload.metric_code}`, {
        target_value: Number(payload.target_value),
        period_code: payload.period_code,
        is_active: payload.is_active,
        notes: payload.notes || null,
      }),
    onSuccess: async () => {
      await Promise.all([queryClient.invalidateQueries({ queryKey: ["productivity", "kpis"] }), queryClient.invalidateQueries({ queryKey: ["productivity", "summary"] })]);
    },
  });

  if (kpisQuery.isLoading || summaryQuery.isLoading) return <LoadingState label="Loading productivity" />;
  if (kpisQuery.isError) return <ErrorState message={kpisQuery.error.message} onRetry={() => void kpisQuery.refetch()} />;
  if (summaryQuery.isError) return <ErrorState message={summaryQuery.error.message} onRetry={() => void summaryQuery.refetch()} />;

  const canManage = hasPermission(user, "productivity.manage");

  return (
    <div className="route-stack" data-route="productivity">
      <PageHeader kicker="Productivity" title="Team KPI performance" copy="Daily targets and actual operational throughput for order processing and logistics." />
      <section className="dub-card productivity-date-filter">
        <label>Start date<input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} /></label>
        <label>End date<input type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} /></label>
      </section>
      <section className="productivity-team-stack">
        {(summaryQuery.data?.teams || []).map((team) => (
          <article className="dub-card productivity-team-card" key={team.team_code}>
            <div className="dub-card-head">
              <div>
                <p className="dub-card-label">{team.team_label}</p>
                <h2 className="dub-heading-sm">{team.total_actions.toLocaleString("en-NG")} actions</h2>
              </div>
            </div>
            <div className="productivity-metrics-grid">
              {team.metrics.map((metric) => (
                <div className="productivity-metric-card" key={metric.metric_code}>
                  <div className="productivity-metric-head">
                    <span>{metric.metric_label}</span>
                    <strong>{percent(metric.attainment_percent)}</strong>
                  </div>
                  <p className="muted">{metric.actual_value} actual / {metric.target_for_range} target</p>
                </div>
              ))}
            </div>
            <DataTable
              rows={team.actors.map((actor) => ({ id: actor.actor_ref, ...actor }))}
              columns={[
                { key: "actor", header: "Actor", render: (actor) => actor.actor_ref },
                { key: "actions", header: "Total actions", render: (actor) => actor.total_actions },
                { key: "metrics", header: "Metrics", render: (actor) => actor.metrics.map((metric) => `${metric.metric_label}: ${metric.actual_value}`).join(" · ") },
              ]}
              emptyTitle="No actor activity in this date range"
            />
          </article>
        ))}
      </section>
      <section className="dub-card productivity-kpi-card">
        <div className="dub-card-head">
          <div>
            <p className="dub-card-label">KPI settings</p>
            <h2 className="dub-heading-sm">Daily targets</h2>
          </div>
        </div>
        <div className="productivity-kpi-grid">
          {(kpisQuery.data?.kpis || []).map((kpi) => (
            <KpiForm key={`${kpi.team_code}-${kpi.metric_code}`} kpi={kpi} disabled={!canManage || updateKpi.isPending} onSave={(next) => updateKpi.mutate(next)} />
          ))}
        </div>
      </section>
    </div>
  );
};

const KpiForm = ({ kpi, disabled, onSave }: { kpi: ProductivityKpi; disabled: boolean; onSave: (kpi: ProductivityKpi) => void }) => {
  const [target, setTarget] = useState(String(kpi.target_value));
  const [active, setActive] = useState(kpi.is_active);
  const [notes, setNotes] = useState(kpi.notes || "");

  return (
    <form className="productivity-kpi-form" onSubmit={(event) => {
      event.preventDefault();
      onSave({ ...kpi, target_value: target, is_active: active, notes });
    }}>
      <strong>{kpi.team_label}</strong>
      <span>{kpi.metric_label}</span>
      <label>Target<input type="number" min="0" value={target} disabled={disabled} onChange={(event) => setTarget(event.target.value)} /></label>
      <label>Notes<textarea value={notes} disabled={disabled} onChange={(event) => setNotes(event.target.value)} /></label>
      <label className="productivity-toggle"><input type="checkbox" checked={active} disabled={disabled} onChange={(event) => setActive(event.target.checked)} /> Active</label>
      <button className="dub-button dub-button-outline" type="submit" disabled={disabled}>Save</button>
    </form>
  );
};
