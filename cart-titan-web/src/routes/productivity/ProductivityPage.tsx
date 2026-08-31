import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { hasPermission } from "../../app/access";
import { api, putJson } from "../../shared/api/client";
import type { ProductivityKpi, ProductivitySummary } from "../../shared/api/types";
import { percent } from "../../shared/formatting/format";
import { ErrorState, LoadingState } from "../../shared/ui/StateViews";
import { useAuth } from "../../shared/auth/AuthContext";

type KpiResponse = {
  metrics: Array<{
    team_code: string;
    team_label: string;
    metric_code: string;
    metric_label: string;
    calculation?: string | null;
    target_label?: string | null;
    weight_percent?: string | number | null;
    measurement_mode?: string | null;
  }>;
  kpis: ProductivityKpi[];
};

type KpiScope = "team" | "individual";
type TeamSummary = ProductivitySummary["teams"][number];
type ActorSummary = TeamSummary["actors"][number];

const today = () => new Date().toISOString().slice(0, 10);

const kpiScopeByCode: Record<string, KpiScope> = {
  order_accuracy: "individual",
  order_backlog: "team",
  orders_picked: "individual",
  delivery_success_rate: "team",
  on_time_delivery_rate: "individual",
  failed_delivery_rate: "individual",
  gkt: "individual",
  behavioural: "individual",
};

const teamDescription: Record<string, string> = {
  order_processing: "Picking, packing and QC before handover to Logistics",
  logistics: "Dispatch, delivery and provider performance",
};

const groupedKpis = (kpis: ProductivityKpi[]) =>
  kpis.reduce<Array<{ team_code: string; team_label: string; kpis: ProductivityKpi[] }>>((groups, kpi) => {
    const existing = groups.find((group) => group.team_code === kpi.team_code);
    if (existing) existing.kpis.push(kpi);
    else groups.push({ team_code: kpi.team_code, team_label: kpi.team_label, kpis: [kpi] });
    return groups;
  }, []);

const weightTotal = (kpis: ProductivityKpi[]) => kpis.reduce((total, kpi) => total + Number(kpi.weight_percent || 0), 0);

const targetText = (kpi: ProductivityKpi) => {
  if (kpi.metric_code === "orders_picked") return "100 / day";
  if (kpi.metric_code === "order_backlog") return "0 / minimal";
  return kpi.target_label || String(kpi.target_value);
};

const formulaText = (kpi: ProductivityKpi) => {
  if (kpi.metric_code === "order_backlog") {
    return "Unprocessed orders at 4:01pm - everything before 4pm must be picked, packed, confirmed and handed to Logistics";
  }
  return kpi.calculation || "Manual score";
};

const drillLabel = (teamCode: string) => (teamCode === "logistics" ? "Provider" : "Packer");

const actorInitials = (value: string) =>
  value
    .split("@")[0]
    .split(/[.\s_-]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("") || "TM";

const teamSummaryFor = (teams: TeamSummary[], teamCode: string) => teams.find((team) => team.team_code === teamCode);

const summaryMetricFor = (team: TeamSummary | undefined, metricCode: string) => team?.metrics.find((metric) => metric.metric_code === metricCode);

const metricActualForActor = (actor: ActorSummary, metricCode: string) =>
  actor.metrics.find((metric) => metric.metric_code === metricCode)?.actual_value || 0;

const kpiValue = (kpi: ProductivityKpi, team: TeamSummary | undefined) => {
  const metric = summaryMetricFor(team, kpi.metric_code);
  if (!metric) {
    return {
      value: "Not captured",
      label: kpiScopeByCode[kpi.metric_code] === "team" ? "whole team" : kpi.team_code === "logistics" ? "provider avg." : "team avg.",
      pending: true,
    };
  }

  if (kpi.metric_code === "orders_picked") {
    return {
      value: `${metric.actual_value}/${metric.target_for_range}`,
      label: "team total",
      pending: false,
    };
  }

  return {
    value: percent(metric.attainment_percent),
    label: "team total",
    pending: metric.attainment_percent == null,
  };
};

const kpiStatus = (metric: ReturnType<typeof summaryMetricFor>) => {
  if (!metric || Number(metric.actual_value || 0) <= 0) return "No data yet";
  if (Number(metric.attainment_percent || 0) >= 100) return "On track";
  return "Behind";
};

const statusTone = (label: string) => (label === "On track" ? "on" : "off");

const productivityMetric = (teams: TeamSummary[]) => summaryMetricFor(teamSummaryFor(teams, "order_processing"), "orders_picked");

export const ProductivityPage = () => {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [startDate, setStartDate] = useState(today());
  const [endDate, setEndDate] = useState(today());
  const [openDrill, setOpenDrill] = useState<string | null>(null);
  const [showAdminControls, setShowAdminControls] = useState(false);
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

  const canManage = hasPermission(user, "productivity.manage");
  const kpiGroups = useMemo(() => groupedKpis(kpisQuery.data?.kpis || []), [kpisQuery.data?.kpis]);
  const summaryTeams = summaryQuery.data?.teams || [];
  const orderProductivity = productivityMetric(summaryTeams);

  if (kpisQuery.isLoading || summaryQuery.isLoading) return <LoadingState label="Loading productivity" />;
  if (kpisQuery.isError) return <ErrorState message={kpisQuery.error.message} onRetry={() => void kpisQuery.refetch()} />;
  if (summaryQuery.isError) return <ErrorState message={summaryQuery.error.message} onRetry={() => void summaryQuery.refetch()} />;

  return (
    <div className="route-stack productivity-page" data-route="productivity">
      <header className="productivity-page-heading">
        <div>
          <h1 className="productivity-title">Productivity</h1>
          <p className="productivity-subtitle">
            How Order Processing and Logistics are scoring against target this period. Team metrics reflect shared outcomes; individual metrics break down by person or provider.
          </p>
        </div>
        <div className="productivity-period-controls">
          <label>From<input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} /></label>
          <label>To<input type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} /></label>
          {canManage ? (
            <button className="dub-button dub-button-outline" type="button" onClick={() => setShowAdminControls((value) => !value)}>
              {showAdminControls ? "Hide targets" : "Edit targets"}
            </button>
          ) : null}
        </div>
      </header>

      <section className="productivity-legend" aria-label="KPI legend">
        <div><span className="productivity-swatch is-team" />Team - one shared number for the whole department</div>
        <span className="productivity-legend-separator" />
        <div><span className="productivity-swatch is-individual" />Individual - click to see each person or provider's score</div>
      </section>

      <section className="productivity-dept-grid" aria-label="Department scorecards">
        {kpiGroups.map((group) => {
          const team = teamSummaryFor(summaryTeams, group.team_code);
          return (
            <article className="productivity-dept" key={group.team_code}>
              <header className="productivity-dept-head">
                <div className="productivity-dept-head-top">
                  <div>
                    <p className="productivity-dept-name">{group.team_label}</p>
                    <p className="productivity-dept-desc">{teamDescription[group.team_code] || "Team KPI performance"}</p>
                  </div>
                  <div className="productivity-dept-score">
                    <div className="productivity-dept-score-num">-</div>
                    <div className="productivity-dept-score-label">no scores captured</div>
                  </div>
                </div>
                <div className="productivity-weight-track">
                  {group.kpis.map((kpi) => (
                    <span
                      className={`productivity-weight-seg is-${kpiScopeByCode[kpi.metric_code] || "individual"}`}
                      key={kpi.metric_code}
                      style={{ width: `${Number(kpi.weight_percent || 0)}%` }}
                    />
                  ))}
                </div>
                <div className="productivity-weight-caption"><span>Scorecard configured</span><span>{weightTotal(group.kpis)}%</span></div>
              </header>

              {group.kpis.map((kpi) => {
                const scope = kpiScopeByCode[kpi.metric_code] || "individual";
                const value = kpiValue(kpi, team);
                const canDrill = scope === "individual";
                const rowId = `${kpi.team_code}-${kpi.metric_code}`;
                return (
                  <section className={`productivity-score-row ${scope === "team" ? "is-team" : ""} ${openDrill === rowId ? "is-open" : ""}`} key={rowId}>
                    <button
                      className="productivity-score-row-main"
                      type="button"
                      disabled={!canDrill}
                      onClick={() => (canDrill ? setOpenDrill((current) => (current === rowId ? null : rowId)) : undefined)}
                    >
                      <span className="productivity-chevron">▸</span>
                      <span className="productivity-kpi-info">
                        <span className="productivity-kpi-name-line">
                          <span className="productivity-kpi-name">{kpi.metric_label}</span>
                          <span className={`productivity-badge is-${scope}`}>{scope === "team" ? "Team" : "Individual"}</span>
                        </span>
                        <span className="productivity-kpi-formula">{formulaText(kpi)}</span>
                      </span>
                      <span className="productivity-kpi-target">
                        <span>Target</span>
                        <strong>{targetText(kpi)}</strong>
                      </span>
                      <span className="productivity-kpi-weight">
                        <strong>{kpi.weight_percent}%</strong>
                        <span>weight</span>
                      </span>
                      <span className="productivity-kpi-value">
                        <strong className={value.pending ? "is-pending" : ""}>{value.value}</strong>
                        <span>{value.label}</span>
                      </span>
                    </button>
                    {canDrill ? <KpiDrilldown kpi={kpi} team={team} /> : null}
                  </section>
                );
              })}
            </article>
          );
        })}
      </section>

      <section>
        <h2 className="productivity-section-label">Pace check - are we on track today</h2>
        <div className="productivity-pace-panel">
          <PaceRow title="Order Backlog" scope="team" subtitle="Must hit 0 by 4:00pm cutoff" leftText="Not captured" rightText="as of now" markerLabel="cutoff 4pm" markerLeft={100} status="No data yet" />
          <PaceRow
            title="Productivity"
            scope="individual"
            subtitle="100 orders/day, team total"
            leftText={`${orderProductivity?.actual_value || 0} of ${orderProductivity?.target_for_range || 100} processed`}
            rightText="expected pace pending"
            markerLabel="expected by now"
            markerLeft={50}
            fill={Math.min(100, Number(orderProductivity?.attainment_percent || 0))}
            status={kpiStatus(orderProductivity)}
          />
          <PaceRow title="Delivery Success Rate" scope="team" subtitle="Delivered / dispatched today, target 95%" leftText="0 delivered / 0 dispatched" rightText="-" markerLabel="target 95%" markerLeft={95} status="No data yet" />
          <PaceRow title="On-Time Delivery Rate" scope="individual" subtitle="Provider average today, target 95%" leftText="0 deliveries logged" rightText="-" markerLabel="target 95%" markerLeft={95} status="No data yet" />
        </div>
      </section>

      {canManage && showAdminControls ? (
        <section className="productivity-admin-panel">
          <div className="productivity-admin-head">
            <div>
              <p className="productivity-admin-kicker">Admin</p>
              <h2>Daily targets</h2>
            </div>
          </div>
          <div className="productivity-admin-grid">
            {kpiGroups.map((group) => (
              <article className="productivity-admin-team" key={group.team_code}>
                <div className="productivity-admin-team-head">
                  <strong>{group.team_label}</strong>
                  <span>{weightTotal(group.kpis)}% configured</span>
                </div>
                <div className="productivity-kpi-grid">
                  {group.kpis.map((kpi) => (
                    <KpiForm key={`${kpi.team_code}-${kpi.metric_code}`} kpi={kpi} disabled={updateKpi.isPending} onSave={(next) => updateKpi.mutate(next)} />
                  ))}
                </div>
              </article>
            ))}
          </div>
        </section>
      ) : null}
    </div>
  );
};

const KpiDrilldown = ({ kpi, team }: { kpi: ProductivityKpi; team: TeamSummary | undefined }) => {
  const actors = team?.actors || [];
  const metric = summaryMetricFor(team, kpi.metric_code);
  const hasAutomaticActorData = Boolean(metric);
  const actorLabel = drillLabel(kpi.team_code);
  const valueHeader = kpi.metric_code === "orders_picked" ? "Orders processed" : kpi.team_code === "logistics" ? "Rate" : "Score";

  return (
    <div className="productivity-drill">
      <div className="productivity-drill-inner">
        {hasAutomaticActorData && actors.length ? (
          <table className="productivity-drill-table">
            <thead>
              <tr>
                <th>{actorLabel}</th>
                <th className="is-num">{valueHeader}</th>
                <th className="is-num">Share of team</th>
                <th className="is-num">vs. target</th>
              </tr>
            </thead>
            <tbody>
              {actors.map((actor) => {
                const actual = metricActualForActor(actor, kpi.metric_code);
                const share = team && team.total_actions > 0 ? `${Math.round((actual / team.total_actions) * 100)}%` : "-";
                const status = actual > 0 ? "On track" : "No data";
                return (
                  <tr key={`${kpi.metric_code}-${actor.actor_ref}`}>
                    <td><span className="productivity-person"><span>{actorInitials(actor.actor_ref)}</span>{actor.actor_ref}</span></td>
                    <td className="is-num productivity-drill-val">{actual}</td>
                    <td className="is-num productivity-drill-val">{share}</td>
                    <td className="is-num"><StatusPill label={status} /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        ) : (
          <div className="productivity-drill-empty">
            {kpi.measurement_mode === "manual" ? `No ${kpi.metric_label.toLowerCase()} scores logged for this period yet.` : "No data logged for this period yet."}
          </div>
        )}
      </div>
    </div>
  );
};

const StatusPill = ({ label }: { label: string }) => <span className={`productivity-status-pill is-${statusTone(label)}`}><span />{label}</span>;

const PaceRow = ({
  title,
  scope,
  subtitle,
  leftText,
  rightText,
  markerLabel,
  markerLeft,
  fill = 0,
  status,
}: {
  title: string;
  scope: KpiScope;
  subtitle: string;
  leftText: string;
  rightText: string;
  markerLabel: string;
  markerLeft: number;
  fill?: number;
  status: string;
}) => (
  <div className="productivity-pace-row">
    <div>
      <div className="productivity-pace-label-line"><span className="productivity-pace-name">{title}</span><span className={`productivity-badge is-${scope}`}>{scope === "team" ? "Team" : "Individual"}</span></div>
      <div className="productivity-pace-sub">{subtitle}</div>
    </div>
    <div>
      <div className="productivity-pace-track">
        <span className="productivity-pace-fill" style={{ width: `${Math.max(0, Math.min(100, fill))}%` }} />
        <span className="productivity-pace-marker" data-label={markerLabel} style={{ left: `${markerLeft}%` }} />
      </div>
      <div className="productivity-pace-numbers"><span>{leftText}</span><span>{rightText}</span></div>
    </div>
    <div className="productivity-pace-status"><StatusPill label={status} /></div>
  </div>
);

const KpiForm = ({ kpi, disabled, onSave }: { kpi: ProductivityKpi; disabled: boolean; onSave: (kpi: ProductivityKpi) => void }) => {
  const [target, setTarget] = useState(String(kpi.target_value));
  const [active, setActive] = useState(kpi.is_active);
  const [notes, setNotes] = useState(kpi.notes || "");

  return (
    <form className="productivity-kpi-form" onSubmit={(event) => {
      event.preventDefault();
      onSave({ ...kpi, target_value: target, is_active: active, notes });
    }}>
      <div className="productivity-kpi-form-title">
        <strong>{kpi.metric_label}</strong>
        <span>{kpi.weight_percent}% - {kpi.measurement_mode === "manual" ? "Manual" : "Auto"}</span>
      </div>
      <label>Target<input type="number" min="0" value={target} disabled={disabled} onChange={(event) => setTarget(event.target.value)} /></label>
      <label>Notes<input value={notes} disabled={disabled} placeholder={targetText(kpi)} onChange={(event) => setNotes(event.target.value)} /></label>
      <label className="productivity-toggle"><input type="checkbox" checked={active} disabled={disabled} onChange={(event) => setActive(event.target.checked)} /> Active</label>
      <button className="dub-button dub-button-outline" type="submit" disabled={disabled}>Save</button>
    </form>
  );
};
