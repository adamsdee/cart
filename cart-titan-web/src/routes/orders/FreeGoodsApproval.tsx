import type { OrderDetail } from "../../shared/api/types";
import { money } from "../../shared/formatting/format";

export function FreeGoodsApproval({ detail, canApprove, busy, approve }: {
  detail: OrderDetail; canApprove: boolean; busy: boolean;
  approve: (reason: string, note: string) => void;
}) {
  const freeItems = detail.lines.length > 0 && detail.lines.every(line => Number(line.quantity_ordered) > 0 && Number(line.line_total_amount) === 0);
  if (!freeItems || Number(detail.order_total_amount) <= 0) return null;
  if (detail.approved_zero_value_exception) return <div className="ct-detail-note">Free merchandise approved. Normal packing and QC checks still apply.</div>;
  if (!["needs_reconciliation", "needs_printing"].includes(detail.current_status)) return null;
  const charges = detail.source_charge_breakdown;
  const explained = charges && Object.values(charges).every(value => Number.isFinite(Number(value)) && Number(value) >= 0)
    && Math.round(Object.values(charges).reduce((sum, value) => sum + Number(value), 0) * 100) === Math.round(Number(detail.order_total_amount) * 100);
  const paid = detail.payment_state === "cleared";
  return <section className="order-detail-card" aria-label="Free merchandise review">
    <h3>Free merchandise review</h3>
    <p>The items are free. Review the paid delivery and fees before releasing this order for packing.</p>
    {charges ? <p>Shipping: {money(charges.shipping)} · Fees: {money(charges.fees)} · Tax: {money(charges.tax)}</p> : null}
    {!explained ? <p>Refresh the source order: verified shipping, fees and tax must explain the full total.</p> : null}
    {!paid ? <p>Delivery and fees must be paid before approval.</p> : null}
    {!canApprove ? <p>An authorised Ops or Finance reviewer must approve this exception.</p> : null}
    {canApprove && explained && paid ? <form className="detail-form-grid" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      const note = String(data.get("note") || "").trim();
      if (note) approve(String(data.get("reason")), note);
    }}>
      <label>Reason<select name="reason" required defaultValue=""><option value="" disabled>Select a reason</option><option value="replacement">Replacement</option><option value="exchange">Exchange</option><option value="goodwill">Goodwill</option><option value="correction">Correction</option></select></label>
      <label>Review note<input name="note" required /></label>
      <button type="submit" className="dub-button dub-button-primary" disabled={busy}>Approve free merchandise</button>
    </form> : null}
  </section>;
}
