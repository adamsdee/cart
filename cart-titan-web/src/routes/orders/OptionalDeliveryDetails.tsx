import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, API_BASE_URL } from "../../shared/api/client";
import { dateTime } from "../../shared/formatting/format";

type SavedDetail = { id: string; current_attempt: boolean; captured_by: string; captured_at: string; rider_name?: string; rider_contact?: string; recipient?: string; note?: string; attachment_name?: string; has_attachment: boolean };
type Details = { assignment_id: string | null; attempt_number?: number; items: SavedDetail[] };
export function OptionalDeliveryDetails({ orderId, canCapture }: { orderId: string; canCapture: boolean }) {
  const client = useQueryClient();
  const form = useRef<HTMLFormElement>(null);
  const [open, setOpen] = useState(false);
  const requestId = useRef(crypto.randomUUID());
  const openedAttempt = useRef<{ assignment_id: string | null; attempt_number?: number } | null>(null);
  const query = useQuery({ queryKey: ["orders", orderId, "delivery-details"], queryFn: () => api<Details>(`/orders/${orderId}/delivery-details`) });
  const save = useMutation({ mutationFn: (data: FormData) => api(`/orders/${orderId}/delivery-details`, { method: "POST", body: data }), onSuccess: async () => {
    requestId.current = crypto.randomUUID(); form.current?.reset(); setOpen(false);
    await client.invalidateQueries({ queryKey: ["orders", orderId] });
  } });
  return <div className="ct-optional-delivery-details">
    <h4>Delivery details · Optional</h4>
    <p className="ct-blocker-meta">Add before or after delivery. Empty fields never block handover or completion.</p>
    {query.isError ? <p>Optional details could not load. <button type="button" onClick={() => void query.refetch()}>Try again</button></p> : null}
    {query.data?.items?.length ? <details><summary>{query.data.items.length} saved {query.data.items.length === 1 ? "entry" : "entries"}</summary>{query.data.items.map(row => <div key={row.id} className="ct-detail-note">
      <strong>{row.current_attempt ? "Current attempt" : "Earlier attempt"} · {dateTime(row.captured_at)}</strong><span>Recorded by {row.captured_by}</span>
      {row.rider_name ? <span>Rider: {row.rider_name}</span> : null}{row.rider_contact ? <span>Rider contact / reference: {row.rider_contact}</span> : null}
      {row.recipient ? <span>Recipient: {row.recipient}</span> : null}{row.note ? <span>{row.note}</span> : null}
      {row.has_attachment ? <a href={`${API_BASE_URL}/orders/${orderId}/delivery-details/${row.id}/attachment`}>Download {row.attachment_name || "attachment"}</a> : null}
    </div>)}</details> : <p className="ct-blocker-meta">No optional details saved.</p>}
    {canCapture && !open ? <button type="button" className="dub-button dub-button-outline" disabled={query.isPending || query.isError} onClick={() => { openedAttempt.current = query.data || null; setOpen(true); }}>Add delivery details (optional)</button> : null}
    {canCapture && open ? <form ref={form} className="detail-form-grid" aria-label="Optional delivery details" onChange={() => { requestId.current = crypto.randomUUID(); save.reset(); }} onSubmit={event => { event.preventDefault(); if (!save.isPending) {
        const data = new FormData(event.currentTarget);
        data.set("request_id", requestId.current);
        if (openedAttempt.current?.attempt_number) data.set("expected_attempt", String(openedAttempt.current.attempt_number));
        if (openedAttempt.current?.assignment_id) data.set("expected_assignment_id", openedAttempt.current.assignment_id);
        const file = data.get("attachment"); if (file instanceof File && !file.size) data.delete("attachment");
        save.mutate(data);
      } }}>
      <fieldset disabled={save.isPending}><label>Rider name (optional)<input name="rider_name" maxLength={255} /></label>
      <label>Rider phone / reference (optional)<input name="rider_contact" maxLength={255} /></label>
      <label>Recipient (optional)<input name="recipient" maxLength={255} /></label>
      <label>Supporting photo or document (optional)<input name="attachment" type="file" accept="image/jpeg,image/png,image/webp,application/pdf" /></label>
      <p className="ct-blocker-meta">JPG, PNG, WEBP or PDF. Up to 10 MB.</p>
      <label>Note (optional)<textarea name="note" maxLength={2000} /></label></fieldset>
      {save.error ? <p role="alert">{save.error.message} Delivery completion remains available through the usual action.</p> : null}
      <div className="hero-actions"><button type="submit" className="dub-button dub-button-primary" disabled={save.isPending || query.isPending || query.isError}>{save.isPending ? "Saving…" : "Save available details"}</button><button type="button" className="dub-button dub-button-outline" disabled={save.isPending} onClick={() => { setOpen(false); save.reset(); requestId.current = crypto.randomUUID(); }}>Cancel</button></div>
    </form> : null}
  </div>;
}
