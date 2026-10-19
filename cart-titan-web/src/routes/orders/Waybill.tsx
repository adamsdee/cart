import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { postJson } from "../../shared/api/client";
import type { OrderDetail } from "../../shared/api/types";

export function Waybill({ orderId, assignment, canEdit }: {
  orderId: string; assignment?: OrderDetail["assignments"][number]; canEdit: boolean;
}) {
  const client = useQueryClient();
  const [editing, setEditing] = useState<{ id: string; reference: string | null } | null>(null);
  const [reference, setReference] = useState("");
  const [note, setNote] = useState("");
  const refresh = () => Promise.all(["orders", "deliveries", "order-detail", "order-timeline"].map(key => client.invalidateQueries({ queryKey: [key] })));
  const save = useMutation({
    mutationFn: () => postJson(`/deliveries/${orderId}/waybill`, {
      assignment_id: editing?.id, reference: reference.trim(), expected_reference: editing?.reference, note: note.trim() || null,
    }),
    onSuccess: async () => { await refresh(); setEditing(null); },
  });
  if (!assignment) return null;
  return <div className="ct-detail-note" aria-label="Carrier waybill">
    <div className="hero-actions"><strong>Waybill</strong><span className="ct-mono">{assignment.provider_reference || "Not recorded"}</span>
      {canEdit && !editing ? <button type="button" className="dub-button dub-button-outline compact-btn" onClick={() => {
        setEditing({ id: assignment.id, reference: assignment.provider_reference || null });
        setReference(assignment.provider_reference || ""); setNote(""); save.reset();
      }}>{assignment.provider_reference ? "Edit waybill" : "Add waybill"}</button> : null}
    </div>
    {editing ? <form className="detail-form-grid" onSubmit={event => { event.preventDefault(); if (!save.isPending) save.mutate(); }}>
      <label>Waybill number<input autoFocus required maxLength={255} value={reference} onChange={event => setReference(event.target.value)} /></label>
      {editing.reference ? <label>Reason for correction<input required maxLength={1000} value={note} onChange={event => setNote(event.target.value)} /></label> : null}
      {save.error ? <div role="alert" className="form-error">{save.error.message} <button type="button" onClick={async () => { await refresh(); setEditing(null); save.reset(); }}>Refresh and review current waybill</button></div> : null}
      <div className="hero-actions"><button className="dub-button" type="submit" disabled={save.isPending || !reference.trim() || Boolean(editing.reference && !note.trim())}>{save.isPending ? "Saving…" : "Save waybill"}</button>
        <button className="dub-button dub-button-outline" type="button" disabled={save.isPending} onClick={() => setEditing(null)}>Cancel</button></div>
    </form> : null}
  </div>;
}
