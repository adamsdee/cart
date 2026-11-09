import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { postJson } from "../api/client";
import type { OrderQueueItem } from "../api/types";
import { CloseableDetails, closeContainingDetails } from "../ui/CloseableDetails";
import { workflowActions, runWorkflowJobs, type Eligibility, type WorkflowAction, type WorkflowJob, type WorkflowResult } from "./bulkWorkflow";
import "./bulkWorkflow.css";

export function BulkWorkflow({ rows, kind, disabled, revision, onResolved, onBusy }: {
  rows: OrderQueueItem[]; kind: string; disabled: boolean; revision: number;
  onResolved: (ids: string[]) => void; onBusy: (busy: boolean) => void;
}) {
  const client = useQueryClient();
  const [action, setAction] = useState<WorkflowAction | null>(null);
  const [results, setResults] = useState<WorkflowResult[]>([]);
  const [running, setRunning] = useState(false);
  const [total, setTotal] = useState(0);
  const [matchingOnly, setMatchingOnly] = useState(false);
  const lock = useRef(false);
  const ids = rows.map(row => row.id).sort().join(",");
  const query = useQuery({
    queryKey: ["workflow-eligibility", ids, revision],
    queryFn: () => postJson<{ items: Eligibility[] }>("/workflow/eligibility", { order_operation_ids: rows.map(row => row.id) }),
    enabled: rows.length > 0 && !disabled && !running,
    staleTime: 0,
  });
  useEffect(() => { if (!lock.current) { setAction(null); setMatchingOnly(false); } }, [ids]);
  const items = query.data?.items || [];
  const permitted = workflowActions.filter(def => def.kind === kind && rows.some(row => row.current_status === def.status)
    && items.some(item => Object.hasOwn(item.actions, def.key)));
  const eligibleFor = (key: WorkflowAction) => items.filter(item => item.actions[key] === null);
  const available = permitted.filter(def => eligibleFor(def.key).length > 0);
  const primary = available[0];
  const active = workflowActions.find(def => def.key === action);
  const eligible = action ? eligibleFor(action) : [];
  const blocked = action ? rows.filter(row => !eligible.some(item => item.id === row.id)) : [];
  const providers = eligible[0]?.providers.filter(provider => eligible.every(item => item.providers.some(p =>
    p.code === provider.code && (!matchingOnly || p.matches_order !== false)))) || [];
  const busy = running || disabled || query.isFetching;
  const label = (key: WorkflowAction, text: string) => `${text} (${eligibleFor(key).length})`;

  async function run(jobs: WorkflowJob[], preserveResults = false) {
    if (lock.current || !jobs.length) return;
    const retained = preserveResults ? results.filter(result => !jobs.some(job => job.id === result.id)) : [];
    lock.current = true; setRunning(true); onBusy(true); setTotal(retained.length + jobs.length); setResults(retained); setAction(null);
    try {
      const completed = await runWorkflowJobs(jobs, result => setResults(prev => [...prev, result]));
      onResolved(completed.filter(result => ["updated", "no_change"].includes(result.outcome)).map(result => result.id));
    } finally {
      await Promise.all(["orders", "deliveries", "order-detail", "workflow-eligibility"].map(key => client.invalidateQueries({ queryKey: [key] })));
      lock.current = false; setRunning(false); onBusy(false);
    }
  }
  const retryable = results.filter(result => result.outcome === "failed" || result.outcome === "unknown");
  return <div className="bulk-workflow">
    {rows.length > 0 && <div className="hero-actions">
      {query.isFetching && <span role="status">Checking {rows.length} selected orders…</span>}
      {query.error && <span className="form-error">Eligibility could not be checked. <button type="button" onClick={() => query.refetch()}>Retry check</button></span>}
      {primary && <button type="button" className="dub-button" disabled={busy} onClick={() => setAction(primary.key)}>{label(primary.key, primary.label)}</button>}
      {available.length > 1 && <CloseableDetails className="filter-dropdown"><summary>Other workflow actions</summary><div className="filter-dropdown-menu">
        {available.slice(1).map(def => <button key={def.key} type="button" className="filter-dropdown-option" disabled={busy} onClick={event => { closeContainingDetails(event.currentTarget); setAction(def.key); }}>{label(def.key, def.label)}</button>)}
      </div></CloseableDetails>}
      {!query.isFetching && !query.error && !available.length && <span>No eligible next action for this selection.</span>}
      {permitted.some(def => eligibleFor(def.key).length < rows.length) && <details className="bulk-eligibility"><summary>Eligibility and blocked orders</summary>
        {permitted.map(def => <div key={def.key}><strong>{def.label}: {eligibleFor(def.key).length} eligible</strong><ul>
          {items.filter(item => item.actions[def.key]).map(item => <li key={item.id}>{item.external_order_ref}: {item.actions[def.key]}</li>)}
        </ul></div>)}
      </details>}
    </div>}
    {action && active && <section className="bulk-confirm" role="dialog" aria-label={active.label}>
      <h3>{active.label}</h3><p>{eligible.length} eligible · {blocked.length} blocked. Confirm the work has been completed for these orders.</p>
      {blocked.length > 0 && <ul>{blocked.map(row => <li key={row.id}>{row.external_order_ref}: {items.find(item => item.id === row.id)?.actions[action] || "Refresh eligibility"}</li>)}</ul>}
      <form onSubmit={event => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const jobs = eligible.map(item => ({ id: item.id, reference: item.external_order_ref, action,
          input: { request_id: crypto.randomUUID(), expected_version: item.version,
            note: String(form.get(`note-${item.id}`) || form.get("note") || ""),
            ...(action === "assign" ? { provider_code: String(form.get("provider")), ...(form.get(`estimate-${item.id}`) ? { estimated_delivery_cost_amount: String(form.get(`estimate-${item.id}`)) } : {}) } : {}),
            ...(action === "pickup_complete" ? { pickup_recipient: String(form.get(`recipient-${item.id}`)), pickup_accepted: form.get(`accepted-${item.id}`) === "on" } : {}),
            ...(action === "handover" ? { handover_reference: String(form.get("handover_reference")) } : {}),
            ...(action === "delivered" && form.get(`cost-${item.id}`) ? { actual_delivery_cost_amount: String(form.get(`cost-${item.id}`)) } : {}),
          },
        }));
        void run(jobs);
      }}>
        {action === "assign" && <>
          <label className="bulk-match-filter"><input type="checkbox" checked={matchingOnly} onChange={event => setMatchingOnly(event.target.checked)} />Matching providers only</label>
          <label>Delivery provider<select key={String(matchingOnly)} name="provider" required defaultValue=""><option value="" disabled>Choose provider</option>{providers.map(provider => <option key={provider.code} value={provider.code}>{provider.name}</option>)}</select></label>
        </>}
        {action === "assign" && !providers.length && <p className="form-error">{matchingOnly ? "No provider matches the area and service of every selected order. Turn off Matching providers only to see other approved providers." : "No approved delivery provider is available for every selected order."}</p>}
        {action === "handover" && <label>Receiving provider / handover reference<input name="handover_reference" required maxLength={255} /></label>}
        {action !== "delivered" && <label>{action === "rework" ? "Reason for rework" : "Note (optional)"}<textarea name="note" required={action === "rework"} maxLength={2000} /></label>}
        {action === "pickup_complete" && eligible.map(item => <fieldset key={item.id}><legend>{item.external_order_ref}</legend><label>Collected by<input name={`recipient-${item.id}`} required maxLength={255} /></label><label><input type="checkbox" name={`accepted-${item.id}`} required />Recipient accepted this order</label></fieldset>)}
        {(action === "delivered" || action === "assign") && eligible.map(item => <fieldset key={item.id}><legend>{item.external_order_ref}</legend>
          {action === "delivered" && <label>Delivery confirmation / evidence note<textarea name={`note-${item.id}`} required maxLength={2000} /></label>}
          <label>{action === "delivered" ? "Actual delivery cost (optional)" : "Estimated delivery cost (optional)"}<input name={`${action === "delivered" ? "cost" : "estimate"}-${item.id}`} type="number" min="0" step="0.01" /></label>
        </fieldset>)}
        <div className="hero-actions"><button className="dub-button" type="submit" disabled={busy || !eligible.length || (action === "assign" && !providers.length)}>Apply to {eligible.length} eligible orders</button><button className="dub-button dub-button-outline" type="button" disabled={running} onClick={() => setAction(null)}>Cancel</button></div>
      </form>
    </section>}
    {(running || results.length > 0) && <section className="bulk-results" aria-label="Bulk action results" aria-live="polite">
      <strong>{running ? "Working" : "Finished"}: {results.length}/{total} orders</strong>
      <p>{results.filter(r => ["updated", "no_change"].includes(r.outcome)).length} completed · {results.filter(r => !["updated", "no_change"].includes(r.outcome)).length} need attention</p>
      <ul>{results.map(result => <li key={result.id}><strong>{result.reference}</strong>: {result.outcome.replace("_", " ")} — {result.message}</li>)}</ul>
      {retryable.length > 0 && <button type="button" className="dub-button dub-button-outline" disabled={running || disabled} onClick={() => void run(retryable, true)}>Retry {retryable.length} unresolved orders</button>}
      {!running && <button type="button" className="dub-button dub-button-outline" onClick={() => setResults([])}>Dismiss results</button>}
    </section>}
  </div>;
}
