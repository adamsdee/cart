import { useEffect, useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Clock3, Package, X } from "lucide-react";
import { postJson } from "../../shared/api/client";
import type { OrderDetail } from "../../shared/api/types";

type Props = { detail: OrderDetail; allowed: boolean; onSaved: () => Promise<void> };

export function MarkPendingDrawer({ detail, allowed, onSaved }: Props) {
  const [open, setOpen] = useState(false);
  const [requestId, setRequestId] = useState(() => crypto.randomUUID());
  const [quantities, setQuantities] = useState<Record<string, number>>({});
  const [note, setNote] = useState("");
  const dialogRef = useRef<HTMLDialogElement>(null);
  const selectAllRef = useRef<HTMLInputElement>(null);
  const eligible = detail.lines.filter(line => line.quantity_ordered > 0);
  const allSelected = eligible.length > 0 && eligible.every(line => Object.hasOwn(quantities, line.id));
  const available = allowed && detail.current_status === "ready_to_pack"
    && !detail.resolutions?.some(row => !["closed", "rejected"].includes(row.current_status));
  const valid = Object.keys(quantities).length > 0 && detail.lines.every(line => !Object.hasOwn(quantities, line.id)
    || (Number.isInteger(quantities[line.id]) && quantities[line.id] > 0 && quantities[line.id] <= line.quantity_ordered));
  const save = useMutation({
    mutationFn: () => postJson(`/orders/${detail.id}/mark-pending`, {
      reason: "product_unavailable", note: note.trim(), request_id: requestId,
      items: Object.entries(quantities).map(([order_line_id, missing_quantity]) => ({ order_line_id, missing_quantity })),
    }),
    onSuccess: async () => {
      await onSaved(); setOpen(false); setQuantities({}); setNote(""); setRequestId(crypto.randomUUID());
    },
  });

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return undefined;
    if (open && available) {
      if (!dialog.open) dialog.showModal();
      const previousOverflow = document.body.style.overflow;
      document.body.style.overflow = "hidden";
      return () => { dialog.close(); document.body.style.overflow = previousOverflow; };
    }
    if (dialog.open) dialog.close();
    return undefined;
  }, [open, available]);

  useEffect(() => {
    if (selectAllRef.current) selectAllRef.current.indeterminate = Object.keys(quantities).length > 0 && !allSelected;
  }, [quantities, allSelected, open]);

  const close = () => { if (!save.isPending) { setOpen(false); save.reset(); } };
  const selectLine = (id: string, selected: boolean) => setQuantities(previous => {
    const next = { ...previous };
    if (selected) next[id] = 1; else delete next[id];
    return next;
  });

  if (!available) return null;
  return <>
    <button className="dub-button dub-button-danger compact-btn" type="button" onClick={() => setOpen(true)}>Mark as pending</button>
    <dialog ref={dialogRef} className="pending-sheet" aria-labelledby="pending-sheet-title" aria-describedby="pending-sheet-description"
      onKeyDown={event => {
        if (event.key !== "Tab") return;
        const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>("button:not(:disabled), input:not(:disabled), textarea:not(:disabled), select:not(:disabled), [tabindex='0']"))
          .filter(control => control.getClientRects().length > 0);
        const first = controls[0]; const last = controls[controls.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
      }}
      onCancel={event => { event.preventDefault(); close(); }}
      onClose={() => setOpen(false)}
      onClick={event => { if (event.target === event.currentTarget && event.clientX < event.currentTarget.getBoundingClientRect().left) close(); }}>
      <header className="pending-sheet-header">
        <span className="pending-sheet-clock" aria-hidden="true"><Clock3 size={24} strokeWidth={1.8} /></span>
        <div className="pending-sheet-heading"><h2 id="pending-sheet-title">Mark items as pending</h2>
          <p id="pending-sheet-description">Select the products that cannot be picked. This will pause fulfilment and route the order to Customer Service.</p>
        </div>
        <button className="pending-sheet-close" type="button" aria-label="Close pending drawer" disabled={save.isPending} onClick={close}><X size={20} strokeWidth={1.7} /></button>
      </header>

      <form className="pending-sheet-form" onSubmit={event => { event.preventDefault(); if (valid && !save.isPending) save.mutate(); }}>
        <div className="pending-sheet-body">
          <section className="pending-sheet-section pending-reason-section" aria-labelledby="pending-reason-title">
            <h3 id="pending-reason-title">1. Reason for pending</h3><p className="pending-section-description">Select the main reason. You can add more details below.</p>
            <label className="pending-reason-selected">
              <input type="radio" className="pending-reason-radio" name="pending-reason" checked readOnly value="product_unavailable" aria-label="Product not available" />
              <span className="pending-reason-icon" aria-hidden="true"><Package size={24} strokeWidth={1.5} /></span>
              <span className="pending-reason-copy"><strong>Product not available</strong><span>Item not found on shelf or out of stock.</span></span>
            </label>
          </section>

          <section className="pending-sheet-section pending-items-section" aria-labelledby="pending-items-title">
            <div className="pending-section-heading"><div><h3 id="pending-items-title">2. Select items</h3>
              <p className="pending-section-description">Choose the products that cannot be picked.</p></div>
              <label className="pending-select-all"><input ref={selectAllRef} className="pending-check" type="checkbox" checked={allSelected}
                onChange={event => setQuantities(event.target.checked ? Object.fromEntries(eligible.map(line => [line.id, quantities[line.id] > 0 ? quantities[line.id] : 1])) : {})} />Select all</label>
            </div>
            <div className="pending-items-table" role="table" aria-label="Products that cannot be picked">
              <div className="pending-items-columns" role="row"><span className="pending-product-column" role="columnheader">Product</span><span role="columnheader">Ordered</span><span role="columnheader">Qty unavailable</span></div>
              {detail.lines.map(line => {
                const selected = Object.hasOwn(quantities, line.id);
                return <div className="pending-item-row" key={line.id} role="row">
                  <span role="cell"><input className="pending-check" type="checkbox" aria-label={`Missing ${line.sku}`} checked={selected}
                    disabled={line.quantity_ordered <= 0} onChange={event => selectLine(line.id, event.target.checked)} /></span>
                  <span className="pending-product-placeholder" role="cell" aria-label="Product image unavailable"><Package size={22} strokeWidth={1.4} /></span>
                  <span className="pending-product-copy" role="cell"><strong>{line.product_name_snapshot}</strong><span>{line.sku}</span></span>
                  <span className="pending-ordered-quantity" role="cell">{line.quantity_ordered}</span>
                  <span role="cell"><input className="pending-quantity" aria-label={`Missing quantity ${line.sku}`} type="number" min={1} max={line.quantity_ordered} step={1}
                    disabled={!selected} required={selected} value={selected ? Number.isFinite(quantities[line.id]) ? quantities[line.id] : "" : 0}
                    onChange={event => setQuantities(previous => ({ ...previous, [line.id]: event.target.valueAsNumber }))} /></span>
                </div>;
              })}
            </div>
          </section>

          <section className="pending-sheet-section pending-notes-section" aria-labelledby="pending-notes-title">
            <h3 id="pending-notes-title">3. Additional details (optional)</h3><p className="pending-section-description">Add a note for Customer Service or the warehouse team.</p>
            <textarea className="pending-note" aria-label="Note" maxLength={500} value={note} onChange={event => setNote(event.target.value)}
              placeholder="E.g. checked shelf and overflow bin. Not available at Surulere. Last seen 2 days ago." />
            <div className="pending-note-count" aria-live="polite">{note.length}/500</div>
          </section>
          {save.error ? <p role="alert" className="pending-sheet-error">{save.error.message}</p> : null}
        </div>

        <footer className="pending-sheet-footer">
          <button type="button" className="pending-cancel" disabled={save.isPending} onClick={close}>Cancel</button>
          <button type="submit" className="pending-submit" disabled={!valid || save.isPending}>{save.isPending ? "Saving…" : "Mark as pending"}</button>
        </footer>
      </form>
    </dialog>
  </>;
}
