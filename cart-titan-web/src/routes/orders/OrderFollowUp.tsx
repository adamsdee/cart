import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, postJson } from "../../shared/api/client";
import { dateTime } from "../../shared/formatting/format";
export type FollowUp = { order_id: string; owner_user_id: number | null; owner_name: string | null; owner_active: boolean | null; next_action: string; follow_up_at: string | null; state: "open" | "resolved"; overdue: boolean; revision: number; updated_by: string; updated_at: string; resolved_at?: string | null };
type Snapshot = { item: FollowUp | null; can_manage: boolean; history: Array<{ actor: string; at: string; change: { after: FollowUp; note?: string } }> };
type Owner = { id: number; name: string; email: string };
const localInput = (value?: string | null) => {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0,16);
};
export function OrderFollowUp({ orderId }: { orderId: string }) {
  const client = useQueryClient();
  const [editing, setEditing] = useState<{ item: FollowUp | null; revision: number } | null>(null);
  const requestId = useRef(crypto.randomUUID());
  const query = useQuery({ queryKey: ["orders", orderId, "follow-up"], queryFn: () => api<Snapshot>(`/orders/${orderId}/follow-up`) });
  const candidates = useQuery({ queryKey: ["follow-up-owners"], queryFn: () => api<{ items: Owner[] }>("/logistics-follow-ups/owners"), enabled: Boolean(query.data?.can_manage) });
  const save = useMutation({ mutationFn: (body: object) => postJson(`/orders/${orderId}/follow-up`, body), onSuccess: async () => {
    setEditing(null); requestId.current = crypto.randomUUID();
    await Promise.all([client.invalidateQueries({queryKey:["orders",orderId]}),client.invalidateQueries({queryKey:["logistics-follow-ups"]})]);
  } });
  const data = query.data;
  const item = data?.item;
  const edit = () => { save.reset(); requestId.current = crypto.randomUUID(); setEditing({ item: item?.state === "resolved" ? null : item || null, revision: item?.revision || 0 }); };
  return <section className="order-detail-card ct-order-follow-up" id="sec-follow-up" aria-label="Order follow-up">
    <div className="ct-follow-up-heading"><h3>Follow-up</h3><Link to="/follow-ups">View all follow-ups</Link></div>
    {query.isError ? <p role="alert">Could not load this follow-up. <button type="button" onClick={() => void query.refetch()}>Try again</button></p> : !data || !("item" in data) ? <p>Loading follow-up…</p> : item ? <div className="ct-detail-note">
      <strong>{item.state === "resolved" ? "Resolved" : item.overdue ? "Overdue" : item.follow_up_at ? "Scheduled" : "No date set"}</strong>
      <span>Next action: {item.next_action}</span><span>Owner: {item.owner_name || "Unassigned"}{item.owner_name && item.owner_active === false ? " (inactive — reassign this follow-up)" : ""}</span>
      <span>Next check: {item.follow_up_at ? dateTime(item.follow_up_at) : "No date set"}</span><span className="ct-blocker-meta">Updated by {item.updated_by} · {dateTime(item.updated_at)}</span>
    </div> : <p>No follow-up assigned.</p>}
    <p className="ct-blocker-meta">Staff choose the date. Resolving a follow-up does not complete delivery, refund a payment or change stock.</p>
    {data?.can_manage && !editing ? <div className="hero-actions"><button type="button" className="dub-button dub-button-outline" onClick={edit}>{!item || item.state === "resolved" ? "Assign follow-up" : "Change follow-up"}</button>
      {item?.state === "open" ? <button type="button" className="dub-button dub-button-outline" disabled={save.isPending} onClick={() => save.mutate({ request_id: requestId.current, expected_revision: item.revision, owner_user_id: item.owner_user_id, next_action: item.next_action, follow_up_at: item.follow_up_at, state: "resolved" })}>Resolve follow-up</button> : null}</div> : null}
    {editing ? <form className="detail-form-grid" aria-label="Edit follow-up" onChange={() => { requestId.current = crypto.randomUUID(); save.reset(); }} onSubmit={event => {
      event.preventDefault(); if (save.isPending) return;
      const form = new FormData(event.currentTarget); const date = String(form.get("follow_up_at") || "");
      save.mutate({ request_id: requestId.current, expected_revision: editing.revision, owner_user_id: form.get("owner") ? Number(form.get("owner")) : null,
        next_action: String(form.get("next_action") || "").trim(), follow_up_at: date ? new Date(date).toISOString() : null, state: "open", note: String(form.get("note") || "").trim() || null });
    }}>
      <fieldset disabled={save.isPending}><label>Next action<textarea required name="next_action" maxLength={1000} defaultValue={editing.item?.next_action || ""} /></label>
      <label>Owner (optional)<select aria-label="Owner (optional)" name="owner" defaultValue={editing.item?.owner_user_id || ""}><option value="">Unassigned</option>{editing.item?.owner_user_id && !candidates.data?.items.some(row => row.id === editing.item?.owner_user_id) ? <option value={editing.item.owner_user_id} disabled>{editing.item.owner_name} — unavailable</option> : null}{candidates.data?.items.map(row => <option key={row.id} value={row.id}>{row.name} · {row.email}</option>)}</select></label>
      {candidates.isError ? <p>Staff choices could not load. <button type="button" onClick={() => void candidates.refetch()}>Retry staff list</button></p> : null}
      <label>Next check (optional, your local time)<input type="datetime-local" name="follow_up_at" defaultValue={localInput(editing.item?.follow_up_at)} /></label>
      <label>Change note (optional)<textarea name="note" maxLength={1000} /></label></fieldset>
      <div className="hero-actions"><button type="submit" className="dub-button dub-button-primary" disabled={save.isPending || candidates.isPending}>Save follow-up</button><button type="button" className="dub-button dub-button-outline" disabled={save.isPending} onClick={() => {setEditing(null);save.reset();void query.refetch();}}>Cancel and review current</button></div>
    </form> : null}
    {save.error ? <p role="alert">{save.error.message}</p> : null}
    {data?.history?.length ? <details><summary>Follow-up history</summary>{data.history.map((row,index) => <div key={`${row.at}:${index}`} className="ct-detail-note"><strong>{dateTime(row.at)} · {row.actor}</strong><span>{row.change.after.state === "resolved" ? "Resolved" : "Assigned / updated"} · {row.change.after.owner_name || "Unassigned"}</span><span>{row.change.after.next_action}</span><span>Next check: {row.change.after.follow_up_at ? dateTime(row.change.after.follow_up_at) : "No date set"}</span>{row.change.note ? <span>{row.change.note}</span> : null}</div>)}</details> : null}
  </section>;
}
