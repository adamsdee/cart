import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, postJson } from "../../shared/api/client";
import { money, titleCase } from "../../shared/formatting/format";
import type { StockCase } from "./StockResolution";
import { FinancialPaymentConfirmation } from "./FinancialPaymentConfirmation";
import { WarehouseCancellationConfirmation } from "./WarehouseCancellationConfirmation";
import { ArrowLeftRight, Ban, Check, Package, RotateCcw, Search } from "lucide-react";

type Product = { product_ref: string; sku: string; name: string; unit_price: string; available_quantity: number; currency: string; price_version?: string; stock_state?: string };
type Choice = { outcome: string; product?: Product };
type Decision = { outcome: string; refund_due: string; additional_payment_due: string; requires_finance: boolean; currency: string; decision_hash:string;
  native_preview?: { test_adapter?: boolean };
  contact_channel: string; note: string; recorded_by: string; original_lines: Array<{ sku: string; product_name_snapshot: string; quantity_ordered: number }> };

export function PreviousCustomerDecisions({item}:{item:StockCase}) {
  if (!item.previous_decisions?.length) return null;
  return <details className="pending-sheet-section"><summary>Previous customer decisions · {item.previous_decisions.length}</summary>
    {item.previous_decisions.map((entry,index)=>{
      const previous=entry.decision as Decision & {items?:Array<{original_sku:string;original_amount:string;quantity:number;outcome:string;replacement?:{name:string;unit_price:string}}>} ;
      return <article key={index}><h4>Previous agreement · not applied</h4>
        {previous.items?.map((line,n)=><div className="ct-history-product-change" key={n}>
          <div className="ct-history-product"><small>Unavailable</small><strong>{previous.original_lines.find(original=>original.sku===line.original_sku)?.product_name_snapshot || line.original_sku}</strong><span>{line.quantity} · {money(line.original_amount)}</span></div>
          {line.replacement ? <div className="ct-history-product is-replacement"><small>Proposed replacement</small><strong>{line.replacement.name}</strong><span>{line.quantity} · {money(Number(line.replacement.unit_price)*line.quantity)}</span></div>:<span>Item refund proposed</span>}
        </div>)}
        {previous.outcome==='cancel_order' ? <p>Whole-order cancellation proposed.</p>:null}
        <p>Changed by {entry.abandoned_by}: {entry.reason}</p>
      </article>;
    })}
  </details>;
}

function ReplacementSearch({ selected, choose, quantity, orderId }: { selected?: Product; choose: (product: Product) => void; quantity: number; orderId: string }) {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  useEffect(() => { const timer = window.setTimeout(() => setQuery(search.trim()), 300); return () => window.clearTimeout(timer); }, [search]);
  const products = useQuery({ queryKey: ["replacement-products", orderId, quantity, query], enabled: query.length >= 2,
    queryFn: () => api<{ items: Product[] }>(`/orders/replacement-products?q=${encodeURIComponent(query)}&order_id=${encodeURIComponent(orderId)}&quantity=${quantity}`) });
  return <div className="resolution-replacement-search"><label>Find an available replacement<span className="resolution-search-field"><Search size={15} /><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Search product name or SKU" /></span></label>
    {products.isFetching ? <p>Checking products…</p> : null}
    {products.error ? <p role="alert" className="form-error">{products.error.message}</p> : null}
    <div className="resolution-search-results">{products.data?.items.map(product => <button key={product.product_ref} type="button" className="dub-button dub-button-outline"
      disabled={Number(product.available_quantity) < quantity} onClick={() => { choose(product); setSearch(""); }}>
      <span><strong>{product.name}</strong><small>{product.sku} · {product.stock_state === "verification_pending" ? "Stock check pending" : `${product.available_quantity} available`}</small></span><b>{money(product.unit_price)}</b>
    </button>)}</div>
    {products.data && !products.data.items.length && search.trim().length >= 2 ? <p>No matching products found.</p> : null}
    {selected ? <div className="resolution-selected-product"><Check size={16} /><span><strong>{selected.name}</strong><small>{selected.sku} · {money(selected.unit_price)} each</small></span></div> : null}
  </div>;
}

export function CustomerDecisionForm({ item, orderId, orderTotal, refresh, onCancel, onBusyChange }: {
  item: StockCase; orderId: string; orderTotal: string | number; refresh: () => Promise<void>;
  onCancel: () => void; onBusyChange: (busy: boolean) => void;
}) {
  const quote = useQuery({queryKey:["stock-money-review",orderId,item.id],enabled:item.money_review_required===true,
    queryFn:()=>api<{version:string;original_total:string;items:Array<{id:string;original_paid_amount:string}>}>(`/orders/${orderId}/stock-resolutions/money-review`)});
  const quoted = item.money_review_required!==true || Boolean(quote.data?.version);
  const originalLines = item.items.map(line=>({...line,original_paid_amount:item.money_review_required===true
    ? quote.data?.items.find(row=>row.id===line.id)?.original_paid_amount : line.original_paid_amount}));
  const reviewedTotal = item.money_review_required===true ? quote.data?.original_total : orderTotal;
  const [decision, setDecision] = useState("");
  const [choices, setChoices] = useState<Record<string, Choice>>({});
  const [channel, setChannel] = useState("phone");
  const [note, setNote] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  useEffect(()=>setConfirmed(false),[quote.data?.version]);
  const chooseDecision = (value: string) => {
    setDecision(value); setConfirmed(false);
    setChoices(Object.fromEntries(item.items.map(line => [line.id, { outcome: value === "swap" ? "swap" : "refund" }])));
  };
  const linesReady = item.items.every(line => choices[line.id]?.outcome && (choices[line.id].outcome !== "swap" || choices[line.id].product));
  const amountsKnown = decision === "cancel_order" ? quoted && reviewedTotal != null && Number.isFinite(Number(reviewedTotal)) : originalLines.every(line => line.original_paid_amount != null && Number.isFinite(Number(line.original_paid_amount)));
  const difference = amountsKnown && linesReady ? originalLines.reduce((sum, line) => sum +
    (choices[line.id].outcome === "swap" ? Math.round(Number(choices[line.id].product!.unit_price) * 100) * line.missing_quantity : 0)
    - Math.round(Number(line.original_paid_amount) * 100), 0) / 100 : null;
  const refund = decision === "cancel_order" ? (amountsKnown ? Number(reviewedTotal) : null) : difference == null ? null : Math.max(0, -difference);
  const extra = decision === "cancel_order" ? 0 : difference == null ? null : Math.max(0, difference);
  const ready = decision && confirmed && note.trim().length >= 3 && quoted && amountsKnown && (decision === "cancel_order" || linesReady);
  const save = useMutation({ mutationFn: () => postJson(`/orders/${orderId}/stock-resolutions/decision`, {
    outcome: decision === "cancel_order" ? "cancel_order" : "resolve_items", customer_confirmed: confirmed, contact_channel: channel, note: note.trim(),
    ...(quote.data?.version ? {money_review_version:quote.data.version}:{}),
    items: decision === "cancel_order" ? [] : item.items.map(line => ({ resolution_item_id: line.id, outcome: choices[line.id].outcome,
      replacement_product_ref: choices[line.id].product?.product_ref || null,
      ...(choices[line.id].product?.price_version ? { replacement_price_version: choices[line.id].product!.price_version, replacement_unit_price: choices[line.id].product!.unit_price } : {}) })),
  }), onSettled: refresh });
  useEffect(() => { onBusyChange(save.isPending); return () => onBusyChange(false); }, [save.isPending, onBusyChange]);
  const options = [
    { value: "refund", label: "Partial refund", description: "Refund the missing products. Deliver the rest.", icon: RotateCcw },
    { value: "cancel_order", label: "Full refund", description: "Cancel the entire order and refund the customer.", icon: Ban },
    { value: "swap", label: "Swap products", description: "Choose replacements and check the price difference.", icon: ArrowLeftRight },
  ];
  return <form className="pending-sheet-form resolution-decision-form" aria-label="Customer decision" onSubmit={event => { event.preventDefault(); if (ready && !save.isPending) save.mutate(); }}>
    <div className="pending-sheet-body">
      {item.local_test_adapter ? <p className="resolution-local-note">Local test mode · order and stock changes are simulated.</p>:null}
      {item.money_review_required && quote.isFetching ? <p>Checking the original payment, discounts and tax…</p>:null}
      {quote.error ? <p role="alert" className="form-error">{quote.error.message}</p>:null}
      <section className="pending-sheet-section" aria-labelledby="resolution-customer-choice">
        <h3 id="resolution-customer-choice">1. What did the customer decide?</h3>
        <p className="pending-section-description">Choose the outcome agreed with the customer.</p>
        <div className="resolution-decision-options" role="radiogroup" aria-labelledby="resolution-customer-choice">{options.map(option => <label className={`resolution-decision-option ${decision === option.value ? "is-selected" : ""}`} key={option.value}>
          <input type="radio" name={`customer-decision-${item.id}`} aria-label={option.label} value={option.value} checked={decision === option.value} onChange={() => chooseDecision(option.value)} />
          <option.icon size={19} strokeWidth={1.6} /><span><strong>{option.label}</strong><small>{option.description}</small></span>
        </label>)}</div>
        <label className="resolution-contact-channel">Customer contacted by<select aria-label="Customer contacted by" value={channel} onChange={event => { setChannel(event.target.value); setConfirmed(false); }}><option value="phone">Phone</option><option value="whatsapp">WhatsApp</option><option value="email">Email</option><option value="in_person">In person</option></select></label>
      </section>
      {decision ? <section className="pending-sheet-section" aria-labelledby="resolution-decision-details">
        <h3 id="resolution-decision-details">2. {decision === "cancel_order" ? "Cancel the whole order" : decision === "refund" ? "Refund the missing products" : "Choose replacement products"}</h3>
        <p className="pending-section-description">{decision === "cancel_order" ? "All products will be cancelled. Finance must approve the refund." : decision === "refund" ? "Refund the amount paid for the unavailable quantities. The remaining items will continue." : "Search available products. Any price difference is shown below."}</p>
        {decision === "cancel_order" ? <div className="ct-history-money"><strong>{reviewedTotal == null ? "Checking full refund amount…" : `${money(reviewedTotal)} full refund`}</strong><span>The entire order will be cancelled.</span></div> : <div className="resolution-drawer-products">{originalLines.map(line => <div key={line.id} className="stock-decision-line">
          <div className="resolution-choice-heading"><span className="resolution-product-icon"><Package size={17} /></span><div><strong>{line.name}</strong><small>{line.sku} · {line.missing_quantity} unavailable</small></div><b className="resolution-original-price">{line.original_paid_amount != null ? money(line.original_paid_amount) : "Price not recorded"}</b></div>
          {decision === "swap" ? <>
            {item.items.length > 1 ? <label>Decision for {line.sku}<select aria-label={`Decision for ${line.sku}`} value={choices[line.id]?.outcome || "swap"} onChange={event => { setChoices(previous => ({ ...previous, [line.id]: { outcome: event.target.value } })); setConfirmed(false); }}><option value="swap">Swap this product</option><option value="refund">Refund this product instead</option></select></label> : null}
            {choices[line.id]?.outcome === "swap" ? <ReplacementSearch orderId={orderId} quantity={line.missing_quantity} selected={choices[line.id]?.product} choose={product => { setChoices(previous => ({ ...previous, [line.id]: { outcome: "swap", product } })); setConfirmed(false); }} /> : <p className="resolution-item-refund">Refund {money(line.original_paid_amount)} for this product.</p>}
          </> : <span className="resolution-item-refund">Remove and refund {line.missing_quantity} {line.missing_quantity === 1 ? "item" : "items"}.</span>}
        </div>)}</div>}
      </section> : null}
      {decision ? <section className="pending-sheet-section" aria-labelledby="resolution-review-title">
        <h3 id="resolution-review-title">3. Review and save</h3>
        <div className="resolution-review-money" aria-live="polite">{refund == null || extra == null ? <p>{amountsKnown ? "Select the replacement products to see the final price difference." : "The original price needs checking before this decision can be saved."}</p> : refund > 0 ? <div className="ct-history-money"><strong>Refund customer {money(refund)}</strong><span>{decision === "cancel_order" ? "Full-order refund" : decision === "refund" ? "Amount paid for the missing quantities" : "Difference after replacements and item refunds"} · Finance approval required.</span></div> : extra > 0 ? <div className="ct-history-money"><strong>Customer pays {money(extra)}</strong><span>The additional payment must be confirmed before fulfilment resumes.</span></div> : <div className="ct-history-money is-confirmed"><strong>No price difference</strong><span>No refund or additional payment is needed.</span></div>}</div>
        <label>What did the customer agree?<textarea required minLength={3} maxLength={2000} value={note} onChange={event => { setNote(event.target.value); setConfirmed(false); }} placeholder="Summarise what the customer agreed to." /></label>
        <label className="stock-consent"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} /><span>The customer agreed to this outcome and any payment or refund shown above.</span></label>
        <p className="resolution-save-explanation">Saving records the customer’s decision. The case stays open until the required changes and any payment or refund are confirmed.</p>
      </section> : null}
      {save.error ? <p role="alert" className="pending-sheet-error">{save.error.message}</p> : null}
    </div>
    <footer className="pending-sheet-footer"><button type="button" className="pending-cancel" disabled={save.isPending} onClick={onCancel}>Cancel</button><button type="submit" className="pending-submit" disabled={!ready || save.isPending}>{save.isPending ? "Saving…" : "Save customer decision"}</button></footer>
  </form>;
}

export function StockDecisionActions({ item, orderId, canApprove, canExecute, canRevise = false, canConfirmWarehouse = false, refresh, onBusyChange }: { item: StockCase; orderId: string; canApprove: boolean; canExecute: boolean; canRevise?:boolean; canConfirmWarehouse?:boolean; refresh: () => Promise<void>; onBusyChange: (busy: boolean) => void }) {
  const [note, setNote] = useState("");
  const [financialBusy, setFinancialBusy] = useState(false);
  const [warehouseBusy, setWarehouseBusy] = useState(false);
  const [revisionNote,setRevisionNote]=useState("");
  const [releaseId]=useState(()=>crypto.randomUUID());
  const abandon=useMutation({mutationFn:()=>postJson(`/orders/${orderId}/stock-resolutions/abandon-decision`,{
    request_id:releaseId,decision_hash:item.decision?.decision_hash,note:revisionNote.trim()}),onSettled:refresh});
  const release=useMutation({mutationFn:()=>postJson(`/orders/${orderId}/stock-resolutions/release-stock`,{}),onSettled:refresh});
  const approve = useMutation({ mutationFn: () => postJson(`/orders/${orderId}/stock-resolutions/approve`, { note: note.trim() }), onSuccess: refresh });
  const execute = useMutation({ mutationFn: () => postJson(`/orders/${orderId}/stock-resolutions/execute`, {}), onSettled: refresh });
  const reserve = useMutation({ mutationFn: () => postJson(`/orders/${orderId}/stock-resolutions/reserve-stock`, {}), onSettled: refresh });
  const busy = approve.isPending || execute.isPending || reserve.isPending || financialBusy || warehouseBusy || abandon.isPending || release.isPending;
  useEffect(() => { onBusyChange(busy); return () => onBusyChange(false); }, [busy, onBusyChange]);
  const decision = item.decision as Decision | null | undefined;
  if (!decision) return null;
  return <div className="stock-decision-summary"><h4>{decision.outcome === "cancel_order" ? "Whole order cancellation" : "Customer-approved product changes"}</h4>
    <p>{decision.note}</p><small className="resolution-agreed-channel">Customer agreed by {titleCase(decision.contact_channel)}.</small>
    {["reserving_stock", "stock_reservation_review"].includes(item.status) ? <><p>Replacement stock is awaiting confirmation. The order remains paused.</p>
      {canExecute ? <button className="dub-button dub-button-primary" type="button" disabled={busy} onClick={() => reserve.mutate()}>{reserve.isPending ? "Checking stock…" : "Check replacement reservation"}</button> : null}
      {reserve.error ? <p role="alert" className="form-error">{reserve.error.message}</p> : null}</> : null}
    {Number(decision.additional_payment_due) > 0 ? <div className="ct-history-money"><strong>{money(decision.additional_payment_due)} {item.status === "closed" || item.financial_confirmation_recorded ? "additional payment received" : "additional payment required"}</strong></div> : null}
    {Number(decision.refund_due) > 0 ? <div className="ct-history-money"><strong>{money(decision.refund_due)} {item.status === "closed" || item.financial_confirmation_recorded ? "refund confirmed" : "refund required"}</strong></div> : null}
    {item.status === "awaiting_finance" ? <><p>Waiting for finance approval. Picking remains paused.</p>
      {canApprove ? <form onSubmit={event => { event.preventDefault(); if (note.trim().length >= 3 && !approve.isPending) approve.mutate(); }}>
        <label>Finance approval note<textarea minLength={3} maxLength={2000} required value={note} onChange={event => setNote(event.target.value)} /></label>
        <button type="submit" className="dub-button dub-button-primary" disabled={busy || note.trim().length < 3}>Approve decision</button>
        {approve.error ? <p role="alert" className="form-error">{approve.error.message}</p> : null}</form> : null}</> : null}
    {item.status === "awaiting_payment" ? <p>{item.financial_confirmation_recorded ? "Payment confirmed. Order changes are still pending." : "Waiting for Finance to confirm the additional payment was received."}</p> : null}
    {item.status === "awaiting_refund" ? <p>{item.financial_confirmation_recorded ? "Refund confirmed. Order changes are still pending." : "Waiting for confirmation that the refund was completed."}</p> : null}
    {canApprove && Number(decision.refund_due) > 0 && ["approved", "pending", "awaiting_refund", "needs_review"].includes(item.status) ?
      <FinancialPaymentConfirmation orderId={orderId} amount={decision.refund_due} currency={decision.currency}
        decisionHash={decision.decision_hash} journalRequired={decision.native_preview?.test_adapter === false} confirmation={item.refund_confirmation} refresh={refresh} onBusyChange={setFinancialBusy} disabled={busy} /> : null}
    {canApprove && Number(decision.additional_payment_due) > 0 && ["approved", "pending", "awaiting_payment", "needs_review"].includes(item.status) ?
      <FinancialPaymentConfirmation orderId={orderId} amount={decision.additional_payment_due} currency={decision.currency}
        purpose="additional_payment" decisionHash={decision.decision_hash} journalRequired={decision.native_preview?.test_adapter === false} confirmation={item.additional_payment_confirmation}
        refresh={refresh} onBusyChange={setFinancialBusy} disabled={busy} /> : null}
    {item.status === "needs_review" ? <p>The result needs checking. The order remains paused.</p> : null}
    {item.warehouse_review?.required ? <WarehouseCancellationConfirmation review={item.warehouse_review} orderId={orderId}
      allowed={canConfirmWarehouse} refresh={refresh} onBusyChange={setWarehouseBusy} disabled={busy} /> : null}
    {canExecute && ["approved", "pending", "awaiting_payment", "awaiting_refund", "needs_review"].includes(item.status) ? <button type="button" className="dub-button dub-button-primary" disabled={busy || Boolean(item.warehouse_review?.required && !item.warehouse_review.confirmation)} onClick={() => execute.mutate()}>
      {execute.isPending ? "Checking…" : item.effects?.some(effect => effect.type === "stock_resolution") ? "Check result and continue" : "Apply approved decision"}</button> : null}
    {execute.error ? <p role="alert" className="form-error">{execute.error.message}</p> : null}
    {canRevise && ["releasing_stock","stock_release_review"].includes(item.status) ? <section className="pending-sheet-section">
      <h4>Checking the previous stock commitment</h4><p>The order remains paused until the old reservation is released and storefront stock is confirmed.</p>
      <button type="button" className="dub-button dub-button-outline" disabled={busy} onClick={()=>release.mutate()}>Check stock release</button>
      {release.error ? <p role="alert" className="form-error">{release.error.message}</p> : null}
    </section> : canRevise && !item.financial_confirmation_recorded && !item.effects?.some(effect=>effect.type==="stock_resolution") ? <details>
      <summary>Change the customer decision</summary><p>The previous agreement stays in history. Its stock reservation must be released before a new decision can be saved.</p>
      <label>Why does the customer need a new decision?<textarea minLength={3} maxLength={2000} value={revisionNote} onChange={event=>setRevisionNote(event.target.value)} /></label>
      <button type="button" className="dub-button dub-button-outline" disabled={busy || revisionNote.trim().length<3} onClick={()=>abandon.mutate()}>{abandon.isPending ? "Releasing…":"Release previous decision"}</button>
      {abandon.error ? <p role="alert" className="form-error">{abandon.error.message}</p> : null}
    </details> : null}
    <details><summary>Original ordered products</summary><ul>{decision.original_lines.map((line, index) => <li key={index}>{line.product_name_snapshot} · {line.sku} · {line.quantity_ordered}</li>)}</ul></details>
  </div>;
}
