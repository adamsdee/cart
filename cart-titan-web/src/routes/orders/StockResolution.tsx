import { MarkPendingDrawer } from "./MarkPendingDrawer";
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, postJson } from "../../shared/api/client";
import type { OrderDetail, ResolutionHistory } from "../../shared/api/types";
import { CustomerDecisionForm, StockDecisionActions, PreviousCustomerDecisions } from "./StockDecision";
import { dateTime, money, titleCase } from "../../shared/formatting/format";
import { Check, Clock3, FlaskConical, Package, ShieldCheck, X } from "lucide-react";
import "./ProductResolution.css";
import type { FinancialConfirmation } from "./FinancialPaymentConfirmation";
import type { WarehouseReview } from "./WarehouseCancellationConfirmation";

export type StockCase = {
  id: string; status: string; source: string; reason: string; note: string; outcome?: string; local_test_adapter?: boolean;
  decision?: Record<string, unknown> | null;
  refund_confirmation?: FinancialConfirmation | null;
  additional_payment_confirmation?: FinancialConfirmation | null;
  financial_confirmation_recorded?: boolean;
  money_review_required?: boolean;
  warehouse_review?: WarehouseReview | null;
  previous_decisions?:Array<{decision:Record<string,unknown>;reason:string;abandoned_by:string}>;
  items: Array<{ id: string; order_line_id: string; sku: string; name: string; missing_quantity: number; original_paid_amount?: string; requested_outcome: string; replacement_sku?: string }>;
  effects?: Array<{ id: string; type?: string; status: string }>;
  events: Array<{ type: string; note: string; actor: string; at: string }>;
};

export function useStockRefresh(orderId: string) {
  const client = useQueryClient();
  return async () => {
    await Promise.all([client.invalidateQueries({ queryKey: ["orders"] }), client.invalidateQueries({ queryKey: ["stock-cases", orderId] }), client.invalidateQueries({ queryKey: ["workflow-eligibility", orderId] })]);
  };
}

export function MarkPending({ detail, allowed }: { detail: OrderDetail; allowed: boolean }) {
  const refresh = useStockRefresh(detail.id);
  return <MarkPendingDrawer detail={detail} allowed={allowed} onSaved={refresh} />;
}

export function StockResolutionPanel({ detail, canRecover, canDecide, canApprove }: { detail: OrderDetail; canRecover: boolean; canDecide?: boolean; canApprove?: boolean }) {
  const refresh = useStockRefresh(detail.id);
  const [note, setNote] = useState("");
  const [openCaseId, setOpenCaseId] = useState<string | null>(null);
  const [view, setView] = useState<"decision" | "recovery">("decision");
  const [busy, setBusy] = useState(false);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);
  const query = useQuery({ queryKey: ["stock-cases", detail.id, detail.current_status], queryFn: () => api<{ items: StockCase[] }>(`/orders/${detail.id}/stock-resolutions`),
    enabled: detail.resolutions?.some(item => item.resolution_type === "stock_exception") });
  const recover = useMutation({ mutationFn: () => postJson(`/orders/${detail.id}/stock-resolutions/found-original`, { note: note.trim() }), onSuccess: async () => { setNote(""); await refresh(); } });
  const active = query.data?.items?.filter(item => !["closed", "rejected"].includes(item.status)) || [];
  const selected = active.find(item => item.id === openCaseId);
  const drawerOpen = Boolean(selected);
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog || !drawerOpen) return;
    dialog.showModal();
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { dialog.close(); document.body.style.overflow = previousOverflow; if (openerRef.current?.isConnected) openerRef.current.focus(); };
  }, [drawerOpen]);
  if (!query.isEnabled || !active.length) return query.error ? <p role="alert">Could not load the stock case. Refresh to try again.</p> : null;
  const locked = busy || recover.isPending;
  const close = () => { if (!locked) { setOpenCaseId(null); setNote(""); recover.reset(); } };
  const open = (id: string, mode: "decision" | "recovery") => { openerRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null; setView(mode); setOpenCaseId(id); };
  const stateLabels: Record<string, string> = { requested: "Awaiting customer", awaiting_finance: "Finance review",
    approved: "Ready to apply", awaiting_payment: "Awaiting payment", awaiting_refund: "Awaiting refund", pending: "Applying changes", needs_review: "Needs checking",
    reserving_stock: "Checking replacement stock", stock_reservation_review: "Check replacement stock",
    releasing_stock:"Releasing previous stock",stock_release_review:"Check previous stock release" };
  const renderProducts = (item: StockCase) => <div className="resolution-missing-items">{item.items.map(line => <div className="resolution-missing-item" key={line.id}>
    <span className="resolution-product-icon"><Package size={19} strokeWidth={1.5} /></span>
    <div className="resolution-product-copy"><strong>{line.name}</strong><small>{line.sku}</small></div>
    <div className="resolution-product-amount"><span>{line.missing_quantity} unavailable</span><strong>{line.original_paid_amount != null ? money(line.original_paid_amount) : "Price not recorded"}</strong></div>
  </div>)}</div>;
  return <section className="order-detail-card stock-case-card product-resolution" aria-label="Product resolution">
    <div className="order-detail-card-head"><div className="order-detail-title-row"><span className="order-detail-icon order-detail-icon-amber"><Package size={16} /></span><h3>Product resolution</h3></div><span className="resolution-hold-badge">Fulfilment paused</span></div>
    {active.map(item => <article key={item.id} className="resolution-active-case resolution-case-summary">
      <div className="resolution-case-meta"><span>Missing products <b>{item.items.length}</b></span><span className="resolution-stage"><Clock3 size={12} />{stateLabels[item.status] || titleCase(item.status)}</span></div>
      {renderProducts(item)}
      <div className="resolution-summary-actions">{!item.decision && canRecover ? <button type="button" className="dub-button dub-button-outline resolution-recovery-button" onClick={() => open(item.id, "recovery")}><Check size={14} />Original products found?</button> : <span />}
        <button type="button" className="dub-button dub-button-primary" onClick={() => open(item.id, "decision")}>{canDecide || canApprove ? "Resolve case" : "View case"}</button>
      </div>
    </article>)}
    {selected ? <dialog ref={dialogRef} className="pending-sheet resolution-drawer" aria-labelledby="resolution-drawer-title" aria-describedby="resolution-drawer-description"
      onCancel={event => { event.preventDefault(); close(); }} onClose={() => setOpenCaseId(null)}
      onClick={event => { if (event.target === event.currentTarget && event.clientX < event.currentTarget.getBoundingClientRect().left) close(); }}>
      <header className="pending-sheet-header"><span className="pending-sheet-clock"><Package size={23} strokeWidth={1.7} /></span><div className="pending-sheet-heading"><h2 id="resolution-drawer-title">{view === "recovery" ? "Original products found" : "Resolve case"}</h2><p id="resolution-drawer-description">{detail.external_order_ref} · {view === "recovery" ? "Record where the missing items were found." : "Record the customer’s decision and follow the next steps."}</p></div><button className="pending-sheet-close" type="button" aria-label="Close resolution drawer" disabled={locked} onClick={close}><X size={20} /></button></header>
      <PreviousCustomerDecisions item={selected} />
      {view === "recovery" && !selected.decision && canRecover ? <form className="pending-sheet-form" aria-label="Original product recovery" onSubmit={event => { event.preventDefault(); if (note.trim().length >= 3 && !recover.isPending) recover.mutate(); }}>
        <div className="pending-sheet-body"><section className="pending-sheet-section"><h3>Return these items to picking</h3>{renderProducts(selected)}<label>Where were the original products found?<textarea required minLength={3} maxLength={2000} value={note} onChange={event => setNote(event.target.value)} placeholder="E.g. found the missing items in the overflow bin" /></label><p className="resolution-save-explanation">Order Processing must confirm the recovery. A stock update alone does not clear this case.</p></section>{recover.error ? <p role="alert" className="pending-sheet-error">{recover.error.message}</p> : null}</div>
        <footer className="pending-sheet-footer"><button type="button" className="pending-cancel" disabled={locked} onClick={close}>Cancel</button><button className="pending-submit" type="submit" aria-label="Original products found — return to picking" disabled={locked || note.trim().length < 3}>Return to picking</button></footer>
      </form> : !selected.decision && canDecide ? <CustomerDecisionForm key={selected.id} item={selected} orderId={detail.id} orderTotal={detail.order_total_amount} refresh={refresh} onCancel={close} onBusyChange={setBusy} /> : <div className="pending-sheet-form"><div className="pending-sheet-body"><section className="pending-sheet-section"><h3>{stateLabels[selected.status] || "Case details"}</h3>{renderProducts(selected)}{selected.note ? <p className="resolution-reported-note">{selected.note}</p> : null}
        {!selected.decision ? <p className="resolution-readonly-note">Customer Service will contact the customer and record their decision here.</p> : <StockDecisionActions item={selected} orderId={detail.id} canApprove={Boolean(canApprove)} canExecute={Boolean(canDecide || canApprove)} canRevise={Boolean(canDecide)} canConfirmWarehouse={canRecover} refresh={refresh} onBusyChange={setBusy} />}
        {selected.local_test_adapter ? <p className="resolution-local-note"><FlaskConical size={13} />Local test mode · confirmations are simulated.</p> : null}
      </section></div><footer className="pending-sheet-footer"><button type="button" className="pending-cancel" disabled={locked} onClick={close}>Close</button></footer></div>}
    </dialog> : null}
  </section>;
}

const historyEventLabels: Record<string, string> = {
  stock_shortage_reported: "Missing product reported",
  customer_decision_recorded: "Customer decision saved",
  stock_decision_finance_approved: "Finance approved",
  stock_resolution_applied: "Agreed changes completed",
  stock_original_found: "Original products found",
};

function historyOutcome(item: ResolutionHistory) {
  if (item.status === "closed") {
    if (item.customer_decision === "cancel_order") return "Order cancelled.";
    if (item.outcome === "Original products found") return "Original products found. Returned to fulfilment.";
    if (item.customer_confirmed) return item.resume_status === "needs_printing" ? "Returned for printing." : item.resume_status === "ready_to_pack" ? "Returned to packing." : "Returned to fulfilment.";
    return item.outcome || "Case resolved.";
  }
  const labels: Record<string, string> = {
    requested: item.type === "stock_exception" ? "Waiting for Customer Service." : "Waiting for review.", awaiting_finance: "Waiting for Finance approval.",
    awaiting_refund: "Waiting for refund confirmation.", awaiting_payment: "Waiting for additional payment.",
    approved: "Waiting for the agreed changes to complete.", pending: "Waiting for the agreed changes to complete.",
    needs_review: "The result needs checking.", rejected: "Request rejected.",
  };
  return labels[item.status] || "Case remains open.";
}

export function ResolutionHistoryPanel({ detail, compact = false }: { detail: Pick<OrderDetail, "resolution_history" | "refund_summary">; compact?: boolean }) {
  if (!detail.resolution_history?.length) return null;
  return <section className="order-detail-card resolution-history-card" aria-label="Resolution history">
    {compact ? <div className="order-detail-card-head"><div className="order-detail-title-row"><span className="order-detail-icon order-detail-icon-purple"><ShieldCheck size={15} /></span><h3>Resolution history</h3></div><span className="card-title-count">{detail.resolution_history.length} case{detail.resolution_history.length === 1 ? "" : "s"}</span></div> : <h3>Resolution history</h3>}
    {detail.resolution_history.map(item => {
      const closed = item.status === "closed";
      const swaps = item.items.filter(line => line.outcome === "swap");
      const refund = Number(item.refund_due || 0);
      const refundConfirmed = refund > 0 && Number(item.refund_confirmed_amount || 0) >= refund;
      const extra = Number(item.additional_payment_due || 0);
      const extraConfirmed=extra>0 && Number(item.additional_payment_confirmed_amount || 0)>=extra;
      const title = item.customer_decision === "cancel_order" ? "Order cancellation" : swaps.length === item.items.length && swaps.length > 0 ? closed ? "Missing product replaced" : "Replacement agreed" : item.items.some(line => line.outcome === "refund") ? "Missing product refund" : item.type === "stock_exception" ? "Product unavailable" : titleCase(item.type);
      return <article key={item.id} className="resolution-history-case">
        <div className="ct-history-case-heading"><span className={`ct-history-state-icon ${closed || item.status === "rejected" ? "is-closed" : "is-open"}`}>{closed ? <Check size={13} /> : <Clock3 size={13} />}</span><span className="ct-history-case-title"><strong>{title}</strong><small>{new Date(item.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "short" })}</small></span><span className="ct-history-status">{closed ? "Resolved" : item.status === "rejected" ? "Rejected" : "Open"}</span></div>
        <div className="ct-history-products">{item.items.map((line, index) => <div className="ct-history-product-change" key={`${line.sku}-${index}`}>
          <div className="ct-history-product"><small>Unavailable</small><strong>{line.name}</strong><span>{line.quantity} {line.quantity === 1 ? "item" : "items"}{line.original_amount != null ? ` · ${money(line.original_amount)}` : " · Price not recorded"}</span></div>
          {line.outcome === "swap" ? <div className="ct-history-product is-replacement"><small>Replaced with</small><strong>{line.replacement_name || line.replacement_sku || "Replacement not recorded"}</strong><span>{line.quantity} {line.quantity === 1 ? "item" : "items"}{line.replacement_amount != null ? ` · ${money(line.replacement_amount)}` : " · Price not recorded"}</span></div> : <span className="ct-history-item-outcome">{line.outcome === "refund" ? "Item removed for refund" : line.outcome === "original_found" ? "Original product found" : line.outcome === "cancel_order" ? "Cancelled with the order" : "Awaiting customer decision"}</span>}
        </div>)}</div>
        {item.customer_confirmed ? <p className="ct-history-agreement">Customer agreed{item.contact_channel ? ` by ${item.contact_channel}` : ""}.{item.approved_by ? " Finance approved." : ""}</p> : null}
        {refund > 0 ? <div className={`ct-history-money ${refundConfirmed ? "is-confirmed" : ""}`}><strong>{money(item.refund_due)} {refundConfirmed ? "refund confirmed" : item.status === "rejected" ? "refund request rejected" : "refund awaiting confirmation"}</strong>{swaps.length === 1 && item.items.length === 1 ? <span>Difference between the original and replacement prices.</span> : null}</div> : null}
        {extra > 0 ? <div className={`ct-history-money ${extraConfirmed ? "is-confirmed" : ""}`}><strong>{money(item.additional_payment_due)} additional payment {extraConfirmed ? "confirmed" : "due"}</strong></div> : null}
        {item.customer_confirmed && swaps.length > 0 && swaps.length === item.items.length && !refund && !extra && item.items.every(line => line.original_amount != null && line.replacement_amount != null && Number(line.original_amount) === Number(line.replacement_amount)) ? <p>No price difference.</p> : null}
        {item.local_test_adapter && (refund > 0 || extra > 0) ? <p className="ct-history-test-note">Local simulation — no real money moved.</p> : null}
        <p className="ct-history-next">{historyOutcome(item)}</p>
        <details className="ct-history-activity"><summary>Activity</summary>
          {item.problem ? <p>{item.problem}</p> : null}
          <p>Reported by {item.reported_by || "the system"} · {dateTime(item.created_at)}</p>
          {item.decision_by ? <p>Customer decision recorded by {item.decision_by} · {dateTime(item.decision_at)}</p> : null}
          {item.approved_by ? <p>Finance approved by {item.approved_by} · {dateTime(item.approved_at)}</p> : null}
          {item.items.map((line, index) => <p key={index}>Original SKU: {line.sku}{line.replacement_sku ? ` · Replacement SKU: ${line.replacement_sku}` : ""}</p>)}
          {item.actions.map(action => <p key={action.id}>{action.type === "stock_resolution" ? "Order adjustments" : titleCase(action.type)}: {titleCase(action.status)}</p>)}
          {item.events.map((event, index) => <p key={index}>{dateTime(event.at)} · {event.actor || "System"} · {historyEventLabels[event.type] || titleCase(event.type)}{event.note ? `: ${event.note.replace(/^(resolve_items|cancel_order):\s*/, "")}` : ""}</p>)}
        </details>
      </article>;
    })}
  </section>;
}
