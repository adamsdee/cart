import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { postJson } from "../../shared/api/client";

type Props = { orderId: string; available: boolean };
export function ReturnReceipt(props: Props) {
  return <ReturnReceiptForm key={props.orderId} {...props} />;
}

function ReturnReceiptForm({ orderId, available }: Props) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [condition, setCondition] = useState("");
  const [reason, setReason] = useState("");
  const [received, setReceived] = useState(false);
  const save = useMutation({
    mutationFn: () => postJson(`/deliveries/${orderId}/receive-return`, {condition, reason: reason.trim(), physically_received: received}),
    onSuccess: async () => { await Promise.all(["orders", "deliveries"].map(key => client.invalidateQueries({queryKey:[key]}))); setOpen(false); },
  });
  if (!available) return null;
  if (!open) return <button type="button" className="dub-button dub-button-outline" onClick={() => setOpen(true)}>Receive returned parcel</button>;
  return <form className="detail-form-grid" aria-label="Returned parcel receipt" onSubmit={event => {event.preventDefault(); if (!save.isPending && received && condition && reason.trim()) save.mutate();}}>
    <p>Record the parcel received back at BuyBetter. Refunds and stock adjustments are handled separately.</p>
    <label>Parcel condition<select required value={condition} onChange={event => setCondition(event.target.value)}><option value="">Select condition</option><option value="intact">Intact</option><option value="damaged">Damaged</option><option value="items_missing">Items missing</option></select></label>
    <label>Return reason<textarea required maxLength={1000} value={reason} onChange={event => setReason(event.target.value)} /></label>
    <label><input type="checkbox" checked={received} onChange={event => setReceived(event.target.checked)} />I confirm the parcel is physically back at BuyBetter</label>
    {save.error ? <p role="alert" className="form-error">{save.error.message}</p> : null}
    <div className="hero-actions"><button className="dub-button" type="submit" disabled={save.isPending || !received || !condition || !reason.trim()}>{save.isPending ? "Saving…" : "Record receipt"}</button><button className="dub-button dub-button-outline" type="button" disabled={save.isPending} onClick={() => {setOpen(false); setCondition(""); setReason(""); setReceived(false); save.reset();}}>Cancel</button></div>
  </form>;
}
