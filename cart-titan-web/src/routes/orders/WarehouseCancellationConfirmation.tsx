import { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { postJson } from "../../shared/api/client";
import { dateTime } from "../../shared/formatting/format";

export type WarehouseReview = {
  required: boolean;
  decision_hash: string;
  items: Array<{ line_ref: string; name: string; sku: string; ordered_quantity: number; reported_missing_quantity: number }>;
  confirmation?: { id: string; actor: string; at: string; note: string;
    items: Array<{ line_ref: string; name: string; quantity_present: number }> } | null;
};

export function WarehouseCancellationConfirmation({ review, orderId, allowed, refresh, onBusyChange, disabled }: {
  review: WarehouseReview; orderId: string; allowed: boolean; refresh: () => Promise<void>;
  onBusyChange: (busy: boolean) => void; disabled: boolean;
}) {
  const [quantities, setQuantities] = useState<Record<string, string>>({});
  const [note, setNote] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const save = useMutation({ mutationFn: () => postJson(`/orders/${orderId}/stock-resolutions/warehouse-confirmation`, {
    decision_hash: review.decision_hash, confirmed, note: note.trim(),
    items: review.items.map(item => ({ line_ref: item.line_ref, quantity_present: Number(quantities[item.line_ref]) })),
  }), onSettled: refresh });
  useEffect(() => { onBusyChange(save.isPending); return () => onBusyChange(false); }, [save.isPending, onBusyChange]);
  if (review.confirmation) return <section className="pending-sheet-section" aria-label="Warehouse cancellation confirmation">
    <h4>Warehouse confirmed goods present</h4>
    <ul>{review.confirmation.items.map(item => <li key={item.line_ref}>{item.name} · {item.quantity_present} physically present</li>)}</ul>
    <small>{review.confirmation.actor} · {dateTime(review.confirmation.at)}</small>
    <p>This records the physical check. Native stock corrections must still finish; reported missing goods remain unavailable.</p>
  </section>;
  if (!allowed) return <p>Waiting for Warehouse to check the goods physically present before cancellation can restore stock.</p>;
  const valid = confirmed && note.trim().length >= 3 && review.items.every(item => {
    const value = quantities[item.line_ref];
    return value !== undefined && value !== "" && Number.isInteger(Number(value)) && Number(value) >= 0
      && Number(value) <= item.ordered_quantity - item.reported_missing_quantity;
  });
  return <form className="pending-sheet-section" aria-label="Warehouse physical stock check" onSubmit={event => {
    event.preventDefault(); if (valid && !disabled && !save.isPending) save.mutate();
  }}>
    <h4>Confirm goods physically present</h4>
    <p>Check every original product before cancellation. Goods reported missing cannot return to sellable stock without an authorised stock count.</p>
    {review.items.map(item => <label key={item.line_ref}>Physically present · {item.name}
      <small>{item.sku} · {item.ordered_quantity} ordered · {item.reported_missing_quantity} reported missing</small>
      <input required type="number" min={0} max={item.ordered_quantity - item.reported_missing_quantity} step={1}
        value={quantities[item.line_ref] ?? ""} disabled={disabled || save.isPending}
        onChange={event => setQuantities(current => ({ ...current, [item.line_ref]: event.target.value }))} />
    </label>)}
    <label>Where were the goods checked?<textarea required minLength={3} maxLength={2000} value={note}
      onChange={event => setNote(event.target.value)} /></label>
    <label className="stock-consent"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />
      <span>I physically checked these goods in the serving warehouse and confirm that they have not been handed to the customer.</span></label>
    <button type="submit" className="dub-button dub-button-primary" disabled={!valid || disabled || save.isPending}>Confirm goods present</button>
    {save.error ? <p role="alert" className="form-error">{save.error.message}</p> : null}
  </form>;
}
