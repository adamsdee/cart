import { useEffect, useState } from "react";

export const PricingRuleEditor = ({ detail, loading, error, saving, onClose, onSave }: {
  detail?: Record<string, unknown>;
  loading: boolean;
  error?: string;
  saving: boolean;
  onClose: () => void;
  onSave: (payload: { customer_charge_amount: string }) => void;
}) => {
  const [amount, setAmount] = useState("");
  useEffect(() => { setAmount(String(detail?.customer_charge_amount ?? "")); }, [detail?.id, detail?.customer_charge_amount]);
  const valid = amount.trim() !== "" && Number.isFinite(Number(amount)) && Number(amount) >= 0;
  return <aside className="drawer settings-drawer" aria-label="Edit pickup or locker price">
    <div className="dub-card-head">
      <div><p className="dub-card-label">Pickup & locker prices</p><h2 className="dub-heading-sm">{String(detail?.area_label || "Loading rate")}</h2></div>
      <button type="button" className="icon-btn" onClick={onClose} aria-label="Close price editor">×</button>
    </div>
    {loading ? <p>Loading rate…</p> : null}
    {error ? <p className="form-error" role="alert">{error}</p> : null}
    {detail ? <form className="settings-form" onSubmit={(event) => {
      event.preventDefault();
      if (valid && !saving) onSave({ customer_charge_amount: Number(amount).toFixed(2) });
    }}>
      <p>{String(detail.store_code || "").toUpperCase()} · {String(detail.currency_code || "NGN")}</p>
      <label>Customer charge (₦)<input type="number" min="0" max="9999999999.99" step="0.01" required value={amount} onChange={(event) => setAmount(event.target.value)} /></label>
      <p>Saving applies this price immediately to new checkout quotes.</p>
      <button className="dub-button dub-button-primary" type="submit" disabled={!valid || saving}>{saving ? "Saving…" : "Save price"}</button>
    </form> : null}
  </aside>;
};
