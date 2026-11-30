import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, postJson } from "../../shared/api/client";
import { dateTime, money } from "../../shared/formatting/format";

type Action = "failed" | "receive" | "contents" | "redeliver" | "pickup" | "follow_up" | "refund_request" | "close";
type Counts = { line_id: string; received: number; damaged: number };
type State = {
  attempt: number; version: string; relevant: boolean; can_report_failed: boolean; can_receive: boolean; allowed: Action[];
  receipt: { at: string; actor: string; note: string } | null;
  details: { location?: string; condition?: string; items?: Counts[] | null };
  preparation_block_reason?: string | null;
  decision?: { action: Action; reason: string } | null;
  lines: { id: string; name: string; ordered: number }[];
  pickup_routes: { code: string; name: string }[];
  assignments: { id: string; provider: string; reference?: string; assigned_at: string; actual_cost?: number | string; estimated_cost?: number | string; current: boolean }[];
  history: { at: string; actor: string; action: Action; reason: string; expected_attempt: number; location?: string; next_attempt?: number; items?: Counts[] | null }[];
};
const labels: Record<Action, string> = { failed: "Report failed delivery", receive: "Receive returned parcel", contents: "Record returned contents", redeliver: "Prepare reassignment for delivery", pickup: "Change to store pickup", follow_up: "Send for follow-up", refund_request: "Request refund review", close: "Close Logistics follow-up" };

export function ReturnJourney({ orderId, status }: { orderId: string; status: string }) {
  const client = useQueryClient();
  const [editing, setEditing] = useState<{ action: Action; snapshot: State; followUpRevision: number } | null>(null);
  const [counting, setCounting] = useState(false);
  const requestId = useRef(crypto.randomUUID());
  const query = useQuery({ queryKey: ["orders", orderId, "return-journey"], queryFn: () => api<State>(`/orders/${orderId}/return-journey`) });
  const followUp = useQuery({ queryKey: ["orders", orderId, "follow-up"], queryFn: () => api<{ item: { revision: number } | null }>(`/orders/${orderId}/follow-up`), enabled: Boolean(query.data?.receipt) });
  const owners = useQuery({ queryKey: ["follow-up-owners"], queryFn: () => api<{ items: { id: number; name: string }[] }>("/logistics-follow-ups/owners"), enabled: editing?.action === "follow_up" });
  const save = useMutation({ mutationFn: (body: object) => postJson(`/orders/${orderId}/return-journey`, body), onSuccess: async () => {
    setEditing(null); requestId.current = crypto.randomUUID();
    await Promise.all([client.invalidateQueries({ queryKey: ["orders", orderId] }), client.invalidateQueries({ queryKey: ["orders"] }), client.invalidateQueries({ queryKey: ["logistics-follow-ups"] })]);
  } });
  const data = query.data;
  if (!data?.relevant && !["in_progress", "delivery_exception", "returned", "returned_complete"].includes(status)) return null;
  const open = (action: Action) => { if (data) { setEditing({ action, snapshot: data, followUpRevision: followUp.data?.item?.revision || 0 }); setCounting(action === "contents"); requestId.current = crypto.randomUUID(); save.reset(); } };
  const receipt = data?.receipt;
  return <section className="order-detail-card ct-return-journey" id="sec-return" aria-label="Returns and re-delivery">
    <h3>Returns &amp; re-delivery</h3>
    <p className="ct-blocker-meta">Keep this order and its delivery history. Recording a return does not refund money or add stock.</p>
    {query.isError ? <p role="alert">Return details could not load. <button type="button" onClick={() => void query.refetch()}>Try again</button></p> : !data ? <p>Loading return details…</p> : <>
      <div className="ct-detail-note"><strong>{receipt ? "Parcel received back" : data.can_receive ? "Delivery failed · parcel receipt not confirmed" : `Delivery attempt ${data.attempt}`}</strong>
        {receipt ? <><span>{data.details.location || "Location not recorded"} · {receipt.actor} · {dateTime(receipt.at)}</span><span>{data.details.items ? "Contents counted — see below" : "Contents have not been counted. This does not mean nothing came back."}</span></> : <span>Until receipt is confirmed, the parcel may still be with the rider.</span>}
        {data.decision ? <span>{labels[data.decision.action]} · {data.decision.reason}</span> : null}
      </div>
      {data.details.items ? <div className="ct-return-counts" aria-label="Recorded returned contents">{data.details.items.map(item => <div key={item.line_id}><strong>{data.lines.find(line => line.id === item.line_id)?.name || "Earlier order line"}</strong><span>Received: {item.received} · Damaged: {item.damaged}</span></div>)}</div> : null}
      {receipt && !data.decision && data.preparation_block_reason ? <p className="ct-return-review">{data.preparation_block_reason}</p> : null}
      {!editing ? <div className="hero-actions">
        {data.can_report_failed && data.allowed.includes("failed") ? <button type="button" className="dub-button dub-button-outline" onClick={() => open("failed")}>Report failed delivery</button> : null}
        {data.can_receive && data.allowed.includes("receive") ? <button type="button" className="dub-button dub-button-primary" onClick={() => open("receive")}>Receive returned parcel</button> : null}
        {receipt && !data.decision ? (["contents", "redeliver", "pickup", "follow_up", "refund_request", "close"] as Action[]).filter(action => data.allowed.includes(action)).map(action => <button key={action} type="button" className="dub-button dub-button-outline" disabled={(["follow_up", "close"].includes(action) && (!followUp.data || followUp.isError)) || (["redeliver", "pickup"].includes(action) && Boolean(data.preparation_block_reason))} onClick={() => open(action)}>{labels[action]}</button>) : null}
      </div> : null}
    </>}
    {editing ? <form className="detail-form-grid" aria-label={labels[editing.action]} onChange={() => { requestId.current = crypto.randomUUID(); save.reset(); }} onSubmit={event => {
      event.preventDefault(); if (save.isPending) return;
      const form = new FormData(event.currentTarget), action = editing.action;
      const body: Record<string, unknown> = { request_id: requestId.current, expected_version: editing.snapshot.version, expected_attempt: editing.snapshot.attempt, action, reason: String(form.get("reason") || "").trim() };
      if (action === "receive" || action === "contents") {
        body.condition = form.get("condition"); body.location = form.get("location"); body.physically_received = form.get("received") === "on";
        body.items = counting ? editing.snapshot.lines.map(line => ({ line_id: line.id, received: Number(form.get(`received:${line.id}`)), damaged: Number(form.get(`damaged:${line.id}`)) })) : null;
      }
      if (action === "pickup") { body.pickup_route_code = form.get("pickup_route"); body.customer_confirmed = form.get("customer_confirmed") === "on"; }
      if (action === "follow_up") { body.expected_follow_up_revision = editing.followUpRevision; body.owner_user_id = form.get("owner") ? Number(form.get("owner")) : null; body.follow_up_at = form.get("date") ? new Date(String(form.get("date"))).toISOString() : null; }
      if (action === "close") body.expected_follow_up_revision = editing.followUpRevision;
      save.mutate(body);
    }}>
      <strong>{labels[editing.action]}</strong>
      <fieldset disabled={save.isPending}>
        {editing.action === "failed" ? <p>This reports an unsuccessful delivery. It does not confirm that the parcel is back.</p> : null}
        {["receive", "contents"].includes(editing.action) ? <>
          {editing.action === "receive" ? <label className="ct-return-check"><input type="checkbox" name="received" required />I physically received this parcel back.</label> : null}
          <label>Received at<input name="location" maxLength={255} required={editing.action === "receive"} defaultValue={editing.snapshot.details.location || ""} /></label>
          <label>Parcel condition<select name="condition" aria-label="Parcel condition" required defaultValue={editing.snapshot.details.condition || ""}><option value="" disabled>Choose the actual condition</option><option value="intact">Intact</option><option value="damaged">Damaged</option><option value="items_missing">Items missing</option></select></label>
          {editing.action === "receive" ? <label className="ct-return-check"><input type="checkbox" checked={counting} onChange={event => setCounting(event.target.checked)} />I have counted the returned items (optional now).</label> : null}
          {counting ? <div className="ct-return-counts">{editing.snapshot.lines.map(line => { const old = editing.snapshot.details.items?.find(row => row.line_id === line.id); return <div key={line.id}><strong>{line.name} · Ordered: {line.ordered}</strong><label>Received count<input aria-label={`Received: ${line.name}`} type="number" min={0} max={line.ordered} step={1} required name={`received:${line.id}`} defaultValue={old?.received ?? ""} /></label><label>Damaged count<input aria-label={`Damaged: ${line.name}`} type="number" min={0} max={line.ordered} step={1} required name={`damaged:${line.id}`} defaultValue={old?.damaged ?? 0} /></label></div>; })}</div> : <p>Unknown contents stay uncounted. Re-delivery waits for a complete, undamaged count.</p>}
        </> : null}
        {editing.action === "pickup" ? <><label>Store pickup point<select name="pickup_route" aria-label="Store pickup point" required defaultValue=""><option value="" disabled>Choose a store</option>{editing.snapshot.pickup_routes.map(route => <option key={route.code} value={route.code}>{route.name}</option>)}</select></label><label className="ct-return-check"><input type="checkbox" name="customer_confirmed" required />The customer requested this pickup point.</label><p>Staff must prepare and check the parcel, then confirm arrival at the pickup point before collection.</p></> : null}
        {editing.action === "redeliver" ? <p>The parcel goes back to packing and a fresh independent check. You can then assign the previous partner or another approved partner.</p> : null}
        {editing.action === "follow_up" ? <><label>Owner (optional)<select name="owner" aria-label="Owner (optional)" defaultValue=""><option value="">Unassigned</option>{owners.data?.items.map(owner => <option key={owner.id} value={owner.id}>{owner.name}</option>)}</select></label>{owners.isError ? <p>Staff choices could not load. You can save this follow-up unassigned.</p> : null}<label>Next check (optional, your local time)<input type="datetime-local" name="date" /></label></> : null}
        {editing.action === "refund_request" ? <p>This opens a review request for Finance. No money moves and no stock is added.</p> : null}
        {editing.action === "close" ? <p>This closes only the Logistics follow-up. It does not cancel the sale or close a Finance case.</p> : null}
        <label>Reason / next step<textarea name="reason" maxLength={1000} required /></label>
      </fieldset>
      <div className="hero-actions"><button type="submit" className="dub-button dub-button-primary" disabled={save.isPending}>{save.isPending ? "Saving…" : "Save return action"}</button><button type="button" className="dub-button dub-button-outline" disabled={save.isPending} onClick={() => { setEditing(null);save.reset();void query.refetch(); }}>Cancel and review current</button></div>
    </form> : null}
    {save.error ? <p role="alert">{save.error.message}</p> : null}
    {data?.history?.length ? <details><summary>Return history</summary>{data.history.map((row,index) => <div key={`${row.at}:${index}`} className="ct-detail-note"><strong>{labels[row.action]} · Attempt {row.expected_attempt}</strong><span>{row.reason}</span><span>{row.actor} · {dateTime(row.at)}</span>{row.next_attempt ? <span>Next attempt: {row.next_attempt}</span> : null}</div>)}</details> : null}
    {data?.assignments?.length ? <details><summary>Carrier history and costs</summary>{data.assignments.map(row => <div key={row.id} className="ct-detail-note"><strong>{row.provider} · {row.current ? "Current" : "Earlier assignment"}</strong><span>Waybill: {row.reference || "Not recorded"}</span><span>Actual cost: {row.actual_cost == null ? "Not confirmed" : money(row.actual_cost)} · Estimate: {row.estimated_cost == null ? "Not recorded" : money(row.estimated_cost)}</span><span>{dateTime(row.assigned_at)}</span></div>)}</details> : null}
  </section>;
}
