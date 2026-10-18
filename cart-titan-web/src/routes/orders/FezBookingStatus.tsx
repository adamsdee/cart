import type { OrderDetail } from "../../shared/api/types";

export function FezBookingStatus({ detail, refresh, submit, reconcile, busy }: {
  detail: OrderDetail; refresh: () => void; submit?: () => void; reconcile?: (reference: string, note: string) => void; busy: boolean;
}) {
  if (detail.route_code !== "abuja_fez_locker_pickup") return null;
  const row = detail.provider_order_submissions?.find((item) => item.provider_code === "fez");
  const confirmed = Boolean(row?.provider_reference);
  const uncertain = row?.submission_status === "unknown" || (row?.submission_status === "succeeded" && !confirmed);
  const pending = row?.submission_status === "pending" || row?.submission_status === "submitting";
  const held = !detail.is_actionable || detail.payment_state !== "cleared" || detail.reconciliation_block_reasons.length > 0;
  const label = confirmed ? "FEZ booking confirmed" : uncertain ? "FEZ booking outcome unknown" : pending ? "FEZ booking pending" : row ? "FEZ booking blocked" : held ? "FEZ booking blocked by order hold" : "FEZ booking not requested";
  return <div className="ct-detail-note" aria-label="FEZ booking">
    <strong>{label}</strong>
    {confirmed ? <span>Reference: {row?.provider_reference}. Booking confirmation does not mean the parcel has been collected.</span> : null}
    {uncertain ? <span>Check the existing parcel with FEZ before requesting another booking.</span> : null}
    {pending ? <span>The request is saved. Refresh to check its result.</span> : null}
    {!row && !held ? <span>Awaiting QC or the Woo completion trigger.</span> : null}
    {row?.failure_reason ? <span>{row.failure_reason}</span> : null}
    {uncertain && reconcile ? <form onSubmit={(event) => { event.preventDefault(); const form = new FormData(event.currentTarget); reconcile(String(form.get("reference") || ""), String(form.get("note") || "")); }}>
      <label>Existing FEZ reference<input name="reference" required maxLength={80} /></label>
      <label>Review note<input name="note" required /></label>
      <button type="submit" className="dub-button dub-button-outline" disabled={busy}>Verify existing booking</button>
    </form> : null}
    <button type="button" className="dub-button dub-button-outline" onClick={refresh} disabled={busy}>Refresh booking status</button>
    {submit && !held && !confirmed && !uncertain && !pending && (!row || row.submission_status === "blocked") ?
      <button type="button" className="dub-button dub-button-outline" onClick={submit} disabled={busy}>Request FEZ booking</button> : null}
  </div>;
}
