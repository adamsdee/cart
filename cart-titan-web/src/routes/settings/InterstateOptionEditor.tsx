import { useId, useState } from "react";
import { Notice, SelectField, SettingsDrawer, options } from "./SettingsUI";

export const InterstateOptionEditor = ({ meta, loading, error, saving, onClose, onSave }: {
  meta?: Record<string, unknown>;
  loading: boolean;
  error?: string;
  saving: boolean;
  onClose: () => void;
  onSave: (payload: { store_code: string; provider_code: string; checkout_label: string; customer_charge_amount: string }) => void;
}) => {
  const id = useId();
  const [store, setStore] = useState("");
  const [provider, setProvider] = useState("");
  const [label, setLabel] = useState("");
  const [amount, setAmount] = useState("");
  const stores = options(meta?.store_options);
  const providers = options(meta?.provider_options);
  const valid = !loading && stores.some(item => item.value === store) && providers.some(item => item.value === provider)
    && Boolean(label.trim()) && label.length <= 120 && amount.trim() !== ""
    && Number.isInteger(Number(amount)) && Number(amount) >= 0 && Number(amount) <= 9999999999;
  return <SettingsDrawer title="Add interstate option" subtitle="Set a flat customer charge outside Lagos."
    label="Add interstate option" closeLabel="Close interstate option" onClose={onClose}
    dirty={Boolean(store || provider || label || amount)} busy={saving}
    footer={<><span className="settings-footer-note">Applies immediately to new quotes.</span>
      <button className="settings-action primary" type="submit" form={id} disabled={!valid || saving}>{saving ? "Saving…" : "Save option"}</button></>}>
    <form id={id} className="settings-stack" onSubmit={event => { event.preventDefault(); if (valid && !saving) onSave({ store_code: store, provider_code: provider, checkout_label: label.trim(), customer_charge_amount: Number(amount).toFixed(2) }); }}>
      {loading ? <p>Loading partners…</p> : null}
      {error ? <div className="settings-error" role="alert">{error}</div> : null}
      {!loading && !providers.length ? <Notice>No eligible partners are available. Add or complete an approved interstate delivery partner first.</Notice> : null}
      <SelectField label="Store" name="store_code" value={store} choices={stores} onChange={setStore} blank disabled={saving || loading} />
      <SelectField label="Delivery partner" name="provider_code" value={provider} choices={providers} blank disabled={saving || loading}
        onChange={value => { setProvider(value); setLabel(providers.find(item => item.value === value)?.label || ""); }} />
      <label>Name at checkout<input required maxLength={120} value={label} disabled={saving} onChange={event => setLabel(event.target.value)} /></label>
      <label>Customer charge (₦)<input type="number" required min="0" max="9999999999" step="1" value={amount} disabled={saving} onChange={event => setAmount(event.target.value)} /></label>
      <Notice title="What saving does">Adds a separate checkout option outside Lagos for this store. Existing orders, ABC and FEZ prices stay unchanged. This is a flat customer charge; weight surcharges are not calculated.</Notice>
    </form>
  </SettingsDrawer>;
};
