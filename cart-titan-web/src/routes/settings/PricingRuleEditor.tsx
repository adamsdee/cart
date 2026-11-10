import { useId, useState } from "react";

import { History, Notice, SettingsDrawer, money } from "./SettingsUI";

export const PricingRuleEditor = ({
  detail,
  loading,
  error,
  saving,
  onClose,
  onSave,
  interstate = false,
}: {
  interstate?: boolean;
  detail?: Record<string, unknown>;
  loading: boolean;
  error?: string;
  saving: boolean;
  onClose: () => void;
  onSave: (payload: { customer_charge_amount: string }) => void;
}) => {
  const [edited, setEdited] = useState<string | null>(null);
  const amount = edited ?? String(detail?.customer_charge_amount ?? "");
  const id = useId();
  const valid =
    amount.trim() !== "" &&
    Number.isFinite(Number(amount)) &&
    Number(amount) >= 0 &&
    (!interstate || Number.isInteger(Number(amount)));
  const history = Array.isArray(detail?.price_history)
    ? (detail.price_history as Array<Record<string, unknown>>)
    : [];
  return (
    <SettingsDrawer
      title={String(detail?.area_label || "Loading rate")}
      subtitle={
        interstate
          ? "Customer charge for this carrier and region."
          : "What the customer pays to collect this order."
      }
      label={
        interstate ? "Edit interstate price" : "Edit pickup or locker price"
      }
      closeLabel="Close price editor"
      onClose={onClose}
      dirty={
        edited !== null && amount !== String(detail?.customer_charge_amount)
      }
      busy={saving}
      footer={
        <>
          <span className="settings-footer-note">
            Applies immediately to new quotes.
          </span>
          <button
            className="settings-action primary"
            form={id}
            type="submit"
            disabled={!detail || !valid || saving}
          >
            {saving ? "Saving…" : "Save price"}
          </button>
        </>
      }
    >
      <div className="settings-stack">
        {loading ? <p>Loading rate…</p> : null}
        {error ? (
          <div className="settings-error" role="alert">
            {error}
          </div>
        ) : null}
        {detail ? (
          <form
            id={id}
            className="settings-stack"
            onSubmit={(event) => {
              event.preventDefault();
              if (valid && !saving)
                onSave({ customer_charge_amount: Number(amount).toFixed(2) });
            }}
          >
            <Notice
              title={`${String(detail.store_code || "").toUpperCase()} · ${String(detail.currency_code || "NGN")}`}
            >
              Current charge: {money(detail.customer_charge_amount)}
            </Notice>
            <label>
              Customer charge (₦)
              <input
                type="number"
                min="0"
                max="9999999999.99"
                step={interstate ? "1" : "0.01"}
                required
                value={amount}
                disabled={saving}
                onChange={(event) => setEdited(event.target.value)}
              />
            </label>
            <Notice title="What saving does">
              Saving applies this price immediately to new checkout quotes.
              Existing order charges stay recorded.
              {interstate
                ? " Combined interstate checkout uses the higher applicable charge; carrier cost is recorded separately."
                : " A zero charge means free collection."}
            </Notice>
          </form>
        ) : null}
        {detail ? (
          <section aria-label="Price change history">
            <History entries={history} title="Price changes" />
          </section>
        ) : null}
      </div>
    </SettingsDrawer>
  );
};
