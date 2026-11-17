import { useEffect, useId, useRef, useState } from "react";
import { Check, ChevronDown, Search } from "lucide-react";
import type { OrderQueueItem } from "../api/types";
import type { Eligibility } from "./bulkWorkflow";
import { logisticsPartnerTone } from "./logisticsPartnerTone";
import { WorkflowDialog } from "./WorkflowDialog";
import "./assignmentDrawer.css";

type Provider = Eligibility["providers"][number];
export type AssignmentOrder = Pick<OrderQueueItem, "id" | "external_order_ref" | "current_status" | "customer_name" | "delivery_area_label">
  & Partial<Pick<OrderQueueItem, "fulfillment_label" | "item_count" | "payment_state">>;
export type AssignmentDraft = { providerCode: string; estimates: Record<string, string>; note: string };

function PartnerBadge({ provider }: { provider: Provider }) {
  const words = provider.name.trim().split(/[\s_-]+/);
  const initials = words.length > 1 ? words.slice(0, 2).map(word => word[0]).join("") : provider.name.length <= 3 ? provider.name : provider.name.slice(0, 2);
  return <span aria-hidden="true" className={`assignment-partner-badge ct-queue-pill-${logisticsPartnerTone(provider.code)}`}>{initials.toUpperCase()}</span>;
}

function PartnerPicker({ providers, value, onChange, inline = false, loading }: {
  providers: Provider[]; value: string; onChange: (code: string) => void; inline?: boolean; loading: boolean;
}) {
  const [open, setOpen] = useState(inline);
  const [search, setSearch] = useState("");
  const [active, setActive] = useState(-1);
  const input = useRef<HTMLInputElement>(null);
  const listId = useId();
  const labelId = useId();
  const selected = providers.find(provider => provider.code === value);
  const visible = providers.filter(provider => `${provider.name} ${provider.code}`.toLowerCase().includes(search.trim().toLowerCase()));
  const expanded = inline || open;
  const activeProvider = visible[active];
  useEffect(() => { if (activeProvider) document.getElementById(`${listId}-${activeProvider.code}`)?.scrollIntoView?.({ block: "nearest" }); }, [activeProvider?.code, listId]);
  const choose = (provider: Provider) => { onChange(provider.code); setSearch(""); setOpen(false); setActive(-1); input.current?.focus(); };
  return <div className={`assignment-picker${inline ? " assignment-picker-inline" : ""}`} onBlur={event => {
    if (!event.currentTarget.contains(event.relatedTarget)) { setOpen(false); setSearch(""); setActive(-1); }
  }}>
    <label id={labelId} htmlFor={`${listId}-input`} className="assignment-label">Delivery partner</label>
    <div className={`assignment-picker-control${expanded ? " is-open" : ""}`}>
      {selected && !search && <PartnerBadge provider={selected} />}
      <input ref={input} id={`${listId}-input`} role="combobox" aria-labelledby={labelId} aria-autocomplete="list" autoComplete="off"
        aria-expanded={expanded} aria-controls={listId} aria-activedescendant={expanded && activeProvider ? `${listId}-${activeProvider.code}` : undefined}
        value={expanded ? search : selected?.name || ""} placeholder={expanded ? "Search partners…" : "Choose a delivery partner"}
        onClick={() => { setOpen(true); setActive(-1); }}
        onChange={event => { setSearch(event.target.value); setOpen(true); setActive(-1); }}
        onKeyDown={event => {
          if (event.key === "Escape" && open && !inline) { event.preventDefault(); event.stopPropagation(); setOpen(false); setSearch(""); setActive(-1); return; }
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault(); setOpen(true);
            setActive(previous => visible.length ? event.key === "ArrowDown" ? (previous + 1) % visible.length : (previous <= 0 ? visible.length - 1 : previous - 1) : -1);
          }
          if (event.key === "Enter" && expanded) { event.preventDefault(); if (activeProvider) choose(activeProvider); }
        }} />
      {inline ? <Search size={18} aria-hidden="true" /> : <button type="button" aria-label={expanded ? "Close partner choices" : "Show partner choices"} tabIndex={-1} onMouseDown={event => event.preventDefault()}
        onClick={() => { setOpen(!open); setSearch(""); setActive(-1); input.current?.focus(); }}><ChevronDown size={18} /></button>}
    </div>
    {expanded && <div className="assignment-provider-popover">
      <p className="assignment-provider-heading">Available partners</p>
      <div role="listbox" id={listId} aria-labelledby={labelId} aria-busy={loading}>
        {visible.map((provider, index) => <button id={`${listId}-${provider.code}`} key={provider.code} type="button" role="option" aria-label={provider.name}
          aria-selected={provider.code === value} tabIndex={-1} className={`assignment-provider-option${active === index ? " is-active" : ""}`}
          onMouseDown={event => event.preventDefault()} onClick={() => choose(provider)}>
          <PartnerBadge provider={provider} /><span>{provider.name}</span><span className="assignment-provider-check">{provider.code === value && <Check size={18} />}</span>
        </button>)}
      </div>
      {loading ? <p role="status" className="assignment-helper">Checking available partners…</p> : !visible.length && <p role="status" className="assignment-helper">{search ? "No partners found." : "No approved delivery partner is available for every included order."}</p>}
    </div>}
  </div>;
}

export function AssignmentDrawer({ rows, included, providers, ready, loading, blockedCount, onBlockers, close, submit }: {
  rows: AssignmentOrder[]; included: Eligibility[]; providers: Provider[]; ready: boolean; loading: boolean;
  blockedCount: number; onBlockers: () => void; close: () => void; submit: (draft: AssignmentDraft) => void;
}) {
  const bulk = rows.length > 1;
  const [step, setStep] = useState<"choose" | "review">("choose");
  const [providerCode, setProviderCode] = useState("");
  const [estimates, setEstimates] = useState<Record<string, string>>({});
  const [note, setNote] = useState("");
  const heading = useRef<HTMLDivElement>(null);
  const selected = providers.find(provider => provider.code === providerCode);
  const canProceed = ready && included.length > 0 && Boolean(selected);
  const reviewing = !bulk || step === "review";
  const go = (next: "choose" | "review") => { setStep(next); window.requestAnimationFrame(() => heading.current?.focus()); };
  const estimate = (item: Eligibility, single = false) => <label className={`assignment-estimate${single ? " assignment-single-estimate" : ""}`}>
    {single && <span className="assignment-field-title">Cost estimate <span>Optional</span></span>}
    <span className="assignment-money">{single && <span aria-hidden="true">₦</span>}<input aria-label="Estimated delivery cost (optional)" name={`estimate-${item.id}`} type="number" min="0" step="0.01" placeholder="—"
      value={estimates[item.id] || ""} onChange={event => setEstimates(prev => ({ ...prev, [item.id]: event.target.value }))} /></span>
  </label>;
  return <WorkflowDialog sheet className={`assignment-drawer${bulk ? " assignment-drawer-bulk" : ""}`} title={bulk && reviewing ? "Review & assign" : "Assign partner"}
    context={bulk ? `${rows.length} selected · ${included.length} included` : `Order ${rows[0]?.external_order_ref}`} close={close}>
    <form className="assignment-form" onSubmit={event => {
      event.preventDefault();
      if (!canProceed || !event.currentTarget.reportValidity()) return;
      if (bulk && !reviewing) { go("review"); return; }
      submit({ providerCode, estimates, note });
    }}>
      <div className="assignment-body">
        <div ref={heading} tabIndex={-1} className="assignment-step-context">
          {bulk && <nav aria-label="Assignment steps" className="assignment-steps"><span aria-current={!reviewing ? "step" : undefined}>{reviewing ? "✓" : "1"} Choose partner</span><span aria-hidden="true">→</span><span aria-current={reviewing ? "step" : undefined}>2 Review orders</span></nav>}
        </div>
        {!ready && <p className="bulk-notice" role="alert">{loading ? "Checking the latest eligibility…" : "Eligibility is unavailable. Close this review and retry the check before continuing."}</p>}
        {!bulk && included.map(item => { const row = rows.find(row => row.id === item.id); return <section className="assignment-destination" key={item.id} aria-label="Order destination">
          <span className="assignment-helper">DELIVER TO</span><strong>{row?.delivery_area_label || "See order details"}</strong>
          {(row?.fulfillment_label || row?.item_count !== undefined || row?.payment_state) && <div className="assignment-destination-meta">{row?.fulfillment_label && <span>{row.fulfillment_label}</span>}{row?.item_count !== undefined && <span>{row.item_count} items</span>}{row?.payment_state && <span>{row.payment_state === "cleared" ? "Paid" : row.payment_state.replaceAll("_", " ")}</span>}</div>}
        </section>; })}
        {(!bulk || !reviewing) && <PartnerPicker providers={providers} value={providerCode} onChange={setProviderCode} inline={bulk} loading={loading} />}
        {bulk && reviewing && <div className="assignment-selected-partner"><div>{selected ? <><PartnerBadge provider={selected} /><strong>{selected.name}</strong></> : <span role="alert">Selected partner is no longer available.</span>}</div><button className="bulk-link" type="button" aria-label="Change partner" onClick={() => go("choose")}>Change</button></div>}
        {blockedCount > 0 && <div className="bulk-notice"><span>{blockedCount} orders need attention and will stay unchanged.</span><button className="bulk-link" type="button" onClick={onBlockers}>View {blockedCount}</button></div>}
        {reviewing && <>
          {bulk ? <section className="assignment-order-review" aria-label="Included orders and estimates">
            <div className="assignment-review-head"><span>Order</span><span>Destination</span><span>Estimate (₦)</span></div>
            {included.map(item => <div className="assignment-review-row" key={item.id}><strong>{item.external_order_ref}</strong><span>{rows.find(row => row.id === item.id)?.delivery_area_label || "See order details"}</span>{estimate(item)}</div>)}
          </section> : included.map(item => <div className="assignment-cost-group" key={item.id}>{estimate(item, true)}<p className="assignment-helper">Internal estimate. The customer’s delivery charge stays the same.</p></div>)}
          {bulk && <p className="assignment-helper">Internal estimate. The customer’s delivery charge stays the same.</p>}
          <label className="assignment-note"><span className="assignment-field-title">Note <span>Optional</span></span><textarea aria-label="Note (optional)" name="note" maxLength={2000} placeholder="Add instructions for the logistics team…" value={note} onChange={event => setNote(event.target.value)} /></label>
        </>}
      </div>
      <footer className="assignment-footer">
        <p className="assignment-helper">{bulk && !reviewing ? "Review destinations, estimates and a note on the next step." : "Assigning a partner does not record a handover."}</p>
        <div className="assignment-footer-actions">{bulk && reviewing && <span className="assignment-helper">{included.length} included · {blockedCount} excluded</span>}<div>
          <button className="dub-button dub-button-outline" type="button" onClick={bulk && reviewing ? () => go("choose") : close}>{bulk && reviewing ? "Back" : "Cancel"}</button>
          <button className="dub-button dub-button-primary" type="submit" disabled={!canProceed}>{bulk ? reviewing ? `Assign ${included.length} orders` : `Review ${included.length} orders` : "Assign partner"}{bulk && !reviewing && <span aria-hidden="true"> →</span>}</button>
        </div></div>
      </footer>
    </form>
  </WorkflowDialog>;
}
