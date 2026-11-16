import { useEffect, useRef, useState } from "react";
import { Truck } from "lucide-react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { postJson } from "../api/client";
import type { OrderQueueItem } from "../api/types";
import { CloseableDetails, closeContainingDetails } from "../ui/CloseableDetails";
import { WorkflowDialog } from "./WorkflowDialog";
import { workflowActions, runWorkflowJobs, type Eligibility, type WorkflowAction, type WorkflowJob, type WorkflowResult } from "./bulkWorkflow";
import "./bulkWorkflow.css";

const succeeded = (result: WorkflowResult) => result.outcome === "updated" || result.outcome === "no_change";
const outcomeLabels: Record<WorkflowResult["outcome"], string> = {
  updated: "Updated", no_change: "Already completed", skipped: "Skipped", failed: "Failed", unknown: "Result not confirmed",
};

type WorkflowOrder = Pick<OrderQueueItem, "id" | "external_order_ref" | "current_status" | "customer_name" | "delivery_area_label">;

export function BulkWorkflow({ rows, kind, disabled, revision, onResolved, onBusy, onClear, assignmentOnly = false }: {
  rows: WorkflowOrder[]; kind: string; disabled: boolean; revision: number;
  onResolved?: (ids: string[]) => void; onBusy: (busy: boolean) => void; onClear?: () => void;
  assignmentOnly?: boolean;
}) {
  const client = useQueryClient();
  const [action, setAction] = useState<WorkflowAction | null>(null);
  const [reviewOpen, setReviewOpen] = useState(false);
  const [blockersOpen, setBlockersOpen] = useState(false);
  const [blockerSearch, setBlockerSearch] = useState("");
  const [providerSearch, setProviderSearch] = useState("");
  const [providerCode, setProviderCode] = useState("");
  const [resultsOpen, setResultsOpen] = useState(false);
  const [results, setResults] = useState<WorkflowResult[]>([]);
  const [excludedCount, setExcludedCount] = useState(0);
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
  useEffect(() => {
    if (!lock.current) {
      setAction(null); setReviewOpen(false); setBlockersOpen(false);
      setMatchingOnly(false); setProviderCode(""); setProviderSearch("");
    }
  }, [ids]);
  const items = query.data?.items || [];
  const complete = items.length === rows.length && new Set(items.map(item => item.id)).size === rows.length
    && rows.every(row => items.some(item => item.id === row.id && Boolean(item.version)));
  const permitted = workflowActions.filter(def => def.kind === kind && rows.some(row => row.current_status === def.status)
    && items.some(item => Object.hasOwn(item.actions, def.key)));
  const eligibleFor = (key: WorkflowAction) => items.filter(item => item.actions[key] === null);
  const active = assignmentOnly ? permitted.find(def => def.key === "assign") : action ? workflowActions.find(def => def.key === action && def.kind === kind)
    : permitted.find(def => eligibleFor(def.key).length > 0) || permitted[0];
  const eligible = active ? eligibleFor(active.key) : [];
  const blocked = active ? rows.filter(row => !eligible.some(item => item.id === row.id)) : [];
  const providers = eligible[0]?.providers.filter(provider => eligible.every(item => item.providers.some(p =>
    p.code === provider.code && (!matchingOnly || p.matches_order !== false)))) || [];
  const visibleProviders = providers.filter(provider => provider.name.toLowerCase().includes(providerSearch.trim().toLowerCase()));
  const providerValid = visibleProviders.some(provider => provider.code === providerCode);
  useEffect(() => { if (!providerValid) setProviderCode(""); }, [providerValid]);
  const busy = running || disabled || query.isFetching;
  const ready = complete && query.isSuccess && !busy;
  const reasonFor = (row: WorkflowOrder) => active && items.find(item => item.id === row.id)?.actions[active.key]
    || "This action is not available for this order.";
  const filteredBlocked = blocked.filter(row => `${row.external_order_ref} ${row.customer_name} ${reasonFor(row)}`.toLowerCase().includes(blockerSearch.trim().toLowerCase()));
  const groups = new Map<string, WorkflowOrder[]>();
  for (const row of filteredBlocked) { const reason = reasonFor(row); groups.set(reason, [...(groups.get(reason) || []), row]); }

  function openReview() {
    if (!ready || !active || !eligible.length) return;
    if (results.some(result => result.outcome === "unknown" && eligible.some(item => item.id === result.id))) {
      setResultsOpen(true); return;
    }
    setAction(active.key); setProviderCode(""); setProviderSearch(""); setMatchingOnly(false); setReviewOpen(true);
  }
  async function run(jobs: WorkflowJob[], preserveResults = false) {
    if (lock.current || !jobs.length) return;
    const retained = preserveResults ? results.filter(result => !jobs.some(job => job.id === result.id)) : [];
    if (!preserveResults) setExcludedCount(blocked.length);
    lock.current = true; setRunning(true); onBusy(true); setTotal(retained.length + jobs.length);
    setResults(retained); setReviewOpen(false); setBlockersOpen(false); setResultsOpen(true);
    try {
      const completed = await runWorkflowJobs(jobs, result => setResults(prev => [...prev, result]));
      onResolved?.(completed.filter(succeeded).map(result => result.id));
    } finally {
      await Promise.all(["orders", "deliveries", "order-detail", "workflow-eligibility"].map(key => client.invalidateQueries({ queryKey: [key] })));
      lock.current = false; setRunning(false); onBusy(false);
    }
  }
  const retryable = results.filter(result => result.outcome === "failed" || result.outcome === "unknown");
  const successful = results.filter(succeeded);
  const unresolved = results.filter(result => !succeeded(result));

  return <div className={assignmentOnly ? "order-assignment-workflow" : "bulk-workflow"}>
    {assignmentOnly && rows.length > 0 && <button className="dub-button dub-button-primary compact-btn ct-id-primary-action" type="button"
      disabled={!ready || !eligible.length} title={query.isFetching ? "Checking current eligibility…" : query.isError ? "Could not check eligibility. Refresh before continuing." : items[0]?.actions.assign || undefined}
      onClick={openReview}><Truck size={14} />Assign partner</button>}
    {!assignmentOnly && rows.length > 0 && <section className="bulk-selection" aria-label="Selected orders">
      <div className="bulk-selection-count"><span className="bulk-selected-check" aria-hidden="true">✓</span><strong>{rows.length} selected</strong><span className="bulk-muted">This page</span>
        {onClear && <button className="bulk-link" type="button" disabled={busy} onClick={onClear}>Clear</button>}
      </div>
      <div className="bulk-selection-actions">
        {query.isFetching || disabled ? <span role="status" className="bulk-muted">Checking {rows.length} selected orders…</span>
          : query.isError || !complete ? <span className="form-error">Eligibility could not be checked. <button className="bulk-link" type="button" onClick={() => void query.refetch()}>Retry check</button></span>
          : active ? <><span className="bulk-ready-count">{eligible.length} can proceed</span>{blocked.length > 0 && <button className="bulk-link bulk-warning" type="button" onClick={() => { setBlockerSearch(""); setBlockersOpen(true); }}>{blocked.length} need attention</button>}</>
            : <span className="bulk-muted">No eligible next action for this selection.</span>}
        {active && <>
          {permitted.length > 1 ? <CloseableDetails className="filter-dropdown bulk-action-picker"><summary><span>{active.label}</span><span className="sr-only">Other workflow actions</span></summary><div className="filter-dropdown-menu">
            {permitted.filter(def => def.key !== active.key).map(def => <button key={def.key} type="button" className="filter-dropdown-option" disabled={!ready} onClick={event => { closeContainingDetails(event.currentTarget); setAction(def.key); setReviewOpen(false); }}>{def.label} ({eligibleFor(def.key).length})</button>)}
          </div></CloseableDetails> : <span className="bulk-action-name">{active.label}</span>}
          <button type="button" className="dub-button dub-button-primary" aria-label={`${active.label} (${eligible.length})`} disabled={!ready || !eligible.length} onClick={openReview}>Review {eligible.length} orders <span aria-hidden="true">›</span></button>
        </>}
      </div>
    </section>}
    {assignmentOnly && results.length > 0 && <button className="bulk-link" type="button" onClick={() => setResultsOpen(true)}>Assignment result</button>}
    {!assignmentOnly && (running || results.length > 0) && <div className="bulk-result-strip" role="status"><span>{running ? "Working" : "Finished"}: {results.length}/{total} orders · {successful.length} completed · {unresolved.length} need attention</span>
      <button className="bulk-link" type="button" onClick={() => setResultsOpen(true)}>View results</button>
    </div>}
    {reviewOpen && active && <WorkflowDialog title={active.key === "assign" ? "Assign delivery provider" : active.label} context={assignmentOnly ? `Order ${eligible[0]?.external_order_ref || rows[0]?.external_order_ref}` : `Selected orders · ${eligible.length} included`} close={() => setReviewOpen(false)}>
      <form onSubmit={event => {
        event.preventDefault();
        if (!ready || !eligible.length || (active.key === "assign" && !providerValid) || !event.currentTarget.reportValidity()) return;
        const form = new FormData(event.currentTarget);
        const jobs = eligible.map(item => ({ id: item.id, reference: item.external_order_ref, action: active.key,
          input: { request_id: crypto.randomUUID(), expected_version: item.version,
            note: String(form.get(`note-${item.id}`) || form.get("note") || ""),
            ...(active.key === "assign" ? { provider_code: providerCode, ...(form.get(`estimate-${item.id}`) ? { estimated_delivery_cost_amount: String(form.get(`estimate-${item.id}`)) } : {}) } : {}),
            ...(active.key === "pickup_complete" ? { pickup_recipient: String(form.get(`recipient-${item.id}`)), pickup_accepted: form.get(`accepted-${item.id}`) === "on" } : {}),
            ...(active.key === "handover" ? { handover_reference: String(form.get("handover_reference")) } : {}),
            ...(active.key === "delivered" && form.get(`cost-${item.id}`) ? { actual_delivery_cost_amount: String(form.get(`cost-${item.id}`)) } : {}),
          },
        }));
        void run(jobs);
      }}>
        <div className="bulk-dialog-body">
          <p className="bulk-muted">{eligible.length} eligible · {blocked.length} blocked. Review the included orders before applying this action.</p>
          {!ready && <p className="bulk-notice" role="alert">{query.isFetching ? "Checking the latest eligibility…" : "Eligibility is unavailable. Close this review and retry the check before continuing."}</p>}
          {blocked.length > 0 && <div className="bulk-notice"><span>{blocked.length} orders need attention and will stay unchanged.</span><button className="bulk-link" type="button" onClick={() => { setBlockerSearch(""); setBlockersOpen(true); }}>View {blocked.length}</button></div>}
          {active.key === "assign" && <>
            <label>Search providers<input type="search" placeholder="Search approved providers" value={providerSearch} onChange={event => setProviderSearch(event.target.value)} /></label>
            <label>Delivery provider<select name="provider" required value={providerValid ? providerCode : ""} onChange={event => setProviderCode(event.target.value)}><option value="" disabled>Choose provider</option>{visibleProviders.map(provider => <option key={provider.code} value={provider.code}>{provider.name}</option>)}</select></label>
            <label className="bulk-match-filter"><input type="checkbox" checked={matchingOnly} onChange={event => setMatchingOnly(event.target.checked)} />Matching providers only</label>
            {!visibleProviders.length && <p className="form-error">{providerSearch ? "No providers found. Clear the search or change the matching filter." : matchingOnly ? "No provider matches the area and service of every selected order. Turn off Matching providers only to see other approved providers." : "No approved delivery provider is available for every selected order."}</p>}
          </>}
          {active.key === "handover" && <>
            <p className="bulk-muted">Leave blank to use each order’s assigned provider. Add waybill numbers later.</p>
            <label>Receiving provider / handover reference (optional)<input name="handover_reference" maxLength={255} /></label>
          </>}
          {active.key === "rework" && <label>Reason for rework<textarea name="note" required maxLength={2000} /></label>}
          <details className="bulk-disclosure" open={active.key === "delivered" || active.key === "pickup_complete"}>
            <summary>{active.key === "assign" ? `Review ${eligible.length} orders & cost estimates` : `Review ${eligible.length} included orders`}<small>{active.key === "assign" ? "Optional internal estimates · leave blank if unknown" : "Only these orders will be changed"}</small></summary>
            {active.key === "assign" && <p className="bulk-muted">Estimates do not change the customer’s delivery charge.</p>}
            {active.key === "assign" && <div className="bulk-estimate-header"><span>Order</span><span>Destination</span><span>Estimate (₦)</span></div>}
            <div className="bulk-order-list">{eligible.map(item => active.key === "assign" ? <div key={item.id} className="bulk-estimate-row">
              <strong>{item.external_order_ref}</strong><span className="bulk-muted">{rows.find(row => row.id === item.id)?.delivery_area_label || "See order details"}</span>
              <label><span className="sr-only">Estimated delivery cost (optional)</span><input name={`estimate-${item.id}`} type="number" min="0" step="0.01" placeholder="—" /></label>
            </div> : <fieldset key={item.id} className="bulk-order-row"><legend>{item.external_order_ref}</legend>
              {active.key === "handover" && <span className="bulk-muted">{item.providers.find(provider => provider.code === item.provider_code)?.name || item.provider_code}</span>}
              {active.key === "pickup_complete" && <><label>Collected by<input name={`recipient-${item.id}`} required maxLength={255} /></label><label className="bulk-match-filter"><input type="checkbox" name={`accepted-${item.id}`} required />Recipient accepted this order</label></>}
              {active.key === "delivered" && <label>Delivery confirmation / evidence note<textarea name={`note-${item.id}`} required maxLength={2000} /></label>}
              {active.key === "delivered" && <label>Actual delivery cost (optional)<input name={`cost-${item.id}`} type="number" min="0" step="0.01" placeholder="—" /></label>}
            </fieldset>)}</div>
          </details>
          {active.key !== "delivered" && active.key !== "rework" && <details className="bulk-disclosure"><summary>Add a note <span className="bulk-muted">(optional)</span></summary><label><span className="sr-only">Note (optional)</span><textarea name="note" maxLength={2000} placeholder="Add context for the team" /></label></details>}
          {active.key === "assign" && <p className="bulk-muted">Assigning a provider does not record a physical handover.</p>}
        </div>
        <footer className="bulk-dialog-footer"><span className="bulk-muted">{eligible.length} included · {blocked.length} excluded</span><div>
          <button className="dub-button dub-button-outline" type="button" onClick={() => setReviewOpen(false)}>Cancel</button>
          <button className="dub-button dub-button-primary" type="submit" disabled={!ready || !eligible.length || (active.key === "assign" && !providerValid)}>{assignmentOnly ? "Assign partner" : `Apply to ${eligible.length} eligible orders`}</button>
        </div></footer>
      </form>
    </WorkflowDialog>}
    {blockersOpen && active && <WorkflowDialog sheet title={`${blocked.length} orders need attention`} context={`Selected orders · ${active.label}`} close={() => setBlockersOpen(false)}>
      <div className="bulk-dialog-body"><p className="bulk-muted">These orders will stay unchanged. The other {eligible.length} orders can still proceed.</p>
        <label>Search blocked orders<input autoFocus type="search" value={blockerSearch} placeholder="Search order, customer or reason" onChange={event => setBlockerSearch(event.target.value)} /></label>
        {[...groups].map(([reason, group]) => <section key={reason} className="bulk-blocker-group"><h3>{reason}<span>{group.length} orders</span></h3>
          {group.map(row => <div className="bulk-blocker-row" key={row.id}><div><strong>{row.external_order_ref}</strong><p className="bulk-muted">{row.customer_name}</p></div><a href={`/${kind}/${row.id}`} target="_blank" rel="noreferrer">Open order ↗</a></div>)}
        </section>)}
        {!filteredBlocked.length && <p className="bulk-muted">No matching blocked orders.</p>}
        <p className="bulk-muted">Showing blockers for {active.label} only.</p>
      </div><footer className="bulk-dialog-footer"><button className="dub-button" type="button" onClick={() => setBlockersOpen(false)}>Back to {reviewOpen ? "review" : "selection"}</button></footer>
    </WorkflowDialog>}
    {resultsOpen && (running || results.length > 0) && <WorkflowDialog title={assignmentOnly ? "Assignment result" : "Bulk action results"} context={running ? "Applying the reviewed action" : "Every attempted order is accounted for"} busy={running} close={() => setResultsOpen(false)}>
      <section className="bulk-dialog-body" aria-label="Bulk action results" aria-live="polite">
        <strong>{running ? "Working" : "Finished"}: {results.length}/{total} orders</strong>
        <p className="bulk-ready-count">{successful.length} completed · {unresolved.length} need attention</p>
        {unresolved.map(result => <div className="bulk-notice bulk-result-row" key={result.id}><strong>{result.reference} · {outcomeLabels[result.outcome]}</strong><p>{result.message}</p></div>)}
        {retryable.length > 0 && <p className="bulk-muted">Retry checks the original attempt for unresolved orders. Completed orders will stay unchanged.</p>}
        {excludedCount > 0 && <p className="bulk-muted">{excludedCount} excluded orders were left unchanged.</p>}
        {successful.length > 0 && <details className="bulk-disclosure"><summary>View {successful.length} completed orders</summary><ul className="bulk-result-list">{successful.map(result => <li key={result.id}><strong>{result.reference}</strong><span>{outcomeLabels[result.outcome]}</span><p className="bulk-muted">{result.message}</p></li>)}</ul></details>}
      </section>
      <footer className="bulk-dialog-footer"><span className="bulk-muted">{assignmentOnly ? "Assignment status" : `${rows.length} orders remain selected`}</span><div>
        {!running && <button type="button" className="dub-button dub-button-outline" onClick={() => setResultsOpen(false)}>{assignmentOnly ? "Back to order" : "Back to queue"}</button>}
        {retryable.length > 0 && <button type="button" className="dub-button" disabled={running || disabled} onClick={() => void run(retryable, true)}>Retry {retryable.length} unresolved orders</button>}
      </div></footer>
    </WorkflowDialog>}
  </div>;
}
