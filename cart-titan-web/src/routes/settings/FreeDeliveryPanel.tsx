import { useId, useState } from "react";
import {
  Notice,
  PanelHeading,
  SelectField,
  SettingsDrawer,
  dateInput,
  datePayload,
  lagosDate,
  money,
  options,
  text,
  type RecordData,
} from "./SettingsUI";

type Props = {
  rows: Array<RecordData & { id: string }>;
  allRows?: RecordData[];
  meta?: RecordData;
  defaults?: RecordData;
  search: string;
  saving: boolean;
  error?: string;
  canEdit: boolean;
  onSearchChange: (v: string) => void;
  onSave: (body: RecordData) => Promise<unknown>;
};
const lifecycle = (row: RecordData) =>
  (row.lifecycle_status === "expired" ? "done" : text(row.lifecycle_status)) ||
  (!row.is_enabled
    ? "disabled"
    : row.effective_to &&
        new Date(text(row.effective_to)).getTime() <= Date.now()
      ? "done"
      : row.effective_from &&
          new Date(text(row.effective_from)).getTime() > Date.now()
        ? "scheduled"
        : "active");
const destination = (row: RecordData) => text(row.destination_scope) || "lagos";
const areaLabel = (row: RecordData) =>
  destination(row) === "outside_lagos" ? "Outside Lagos" : "Lagos";
const discountPercent = (row: RecordData) =>
  Number(row.discount_percent ?? 100);
const offerLabel = (row: RecordData) =>
  discountPercent(row) === 100
    ? "Free delivery"
    : `${discountPercent(row)}% off delivery`;
const goodsBasis = (row: RecordData) =>
  row.subtotal_basis === "after_discounts"
    ? "Goods after product discounts; excludes delivery and fees."
    : "Discounted goods subtotal when supplied by the storefront, otherwise goods subtotal.";
function offerWindowsOverlap(a: RecordData, b: RecordData) {
  if (
    destination(a) !== destination(b) ||
    a.store_code !== b.store_code ||
    (a.channel_code && b.channel_code && a.channel_code !== b.channel_code)
  )
    return false;
  for (const [left, right] of [
    [a, b],
    [b, a],
  ]) {
    if (!left.effective_to || !right.effective_from) continue;
    const end = new Date(text(left.effective_to)).getTime(),
      start = new Date(text(right.effective_from)).getTime();
    if (end < start || (end === start && left.end_exclusive)) return false;
  }
  return true;
}
export function FreeDeliveryPolicyDirectory({
  rows,
  allRows = rows,
  meta = {},
  defaults = {},
  search,
  saving,
  error,
  canEdit,
  onSearchChange,
  onSave,
}: Props) {
  const [editing, setEditing] = useState<RecordData | null>(null);
  const [view, setView] = useState("active");
  const cards = view === "active" || view === "scheduled";
  const active = rows.filter((r) => lifecycle(r) === view),
    past = rows.filter((r) => !cards || lifecycle(r) !== view);
  const count = (kind: string) =>
    allRows.filter((r) => lifecycle(r) === kind).length;
  const storeOptions = options(meta.store_options),
    channelOptions = options(meta.channel_options);
  const seed = () => ({
    id: "__new__",
    policy_name: "",
    store_code: storeOptions[0]?.value || "",
    channel_code: channelOptions[0]?.value || "woocommerce",
    currency_code: defaults.currency_code || "NGN",
    threshold_amount: defaults.threshold_amount || "100000.00",
    is_enabled: false,
    destination_scope: "lagos",
    discount_percent: "100.00",
    subtotal_basis: "after_discounts",
    end_exclusive: true,
  });
  return (
    <div className="settings-ui settings-stack settings-delivery-offers">
      <PanelHeading
        title="Free delivery & discounts"
        copy="Set where an offer applies, the saving and its dates."
        action={
          canEdit ? (
            <button
              className="settings-action primary"
              type="button"
              disabled={!storeOptions.length || !channelOptions.length}
              onClick={() => setEditing(seed())}
            >
              Add campaign
            </button>
          ) : null
        }
      />
      <label>
        Search campaigns
        <input
          value={search}
          onChange={(e) => onSearchChange(e.target.value)}
          placeholder="Search store, channel or campaign"
        />
      </label>
      <div className="settings-metrics">
        {[
          ["active", "Active"],
          ["scheduled", "Scheduled"],
          ["done", "Ended"],
          ["disabled", "Off"],
        ].map(([key, label]) => (
          <button
            className="settings-link"
            type="button"
            key={key}
            aria-pressed={view === key}
            onClick={() => setView(key)}
          >
            {label} {count(key)}
          </button>
        ))}
      </div>
      {cards
        ? active.map((row) => (
            <section className="settings-campaign" key={row.id}>
              <header>
                <div>
                  <h3>
                    <button
                      className="settings-link"
                      type="button"
                      onClick={() => setEditing(row)}
                    >
                      {text(row.policy_name || "Free delivery")}
                    </button>{" "}
                    <span
                      className={`settings-status ${view === "active" ? "ready" : ""}`}
                    >
                      {view === "active" ? "Active" : "Scheduled"}
                    </span>
                  </h3>
                  <p>
                    {text(row.store_code).toUpperCase()} ·{" "}
                    {text(row.channel_code)} · {areaLabel(row)} ·{" "}
                    {offerLabel(row)}
                  </p>
                </div>
                <button
                  className="settings-link"
                  type="button"
                  onClick={() => setEditing(row)}
                >
                  {canEdit ? "Edit campaign" : "View campaign"} ↗
                </button>
              </header>
              <div className="settings-grid">
                <div>
                  <p>Minimum order value</p>
                  <div className="settings-campaign-total">
                    {money(row.threshold_amount)}
                  </div>
                  <p>and above · {goodsBasis(row)}</p>
                </div>
                <div>
                  <p>Campaign dates · Lagos time</p>
                  <strong>
                    {row.effective_from
                      ? lagosDate(row.effective_from)
                      : "Starts immediately"}
                    <br />→{" "}
                    {row.effective_to
                      ? lagosDate(row.effective_to)
                      : "No end date"}
                  </strong>
                </div>
              </div>
              <div className="settings-campaign-impact">
                <strong>
                  {discountPercent(row) === 100
                    ? "Customer delivery fee: ₦0"
                    : `Example: ₦12,000 delivery → ${money((12000 * (100 - discountPercent(row))) / 100)}`}
                </strong>
                <p>
                  Below {money(row.threshold_amount)} → normal delivery fee.
                </p>
              </div>
            </section>
          ))
        : null}
      {cards && !active.length ? (
        <Notice title={`No matching ${view} campaign`}>
          {search
            ? "Try another search or select a status above."
            : "Check scheduled and previous campaigns before adding a new one."}
        </Notice>
      ) : null}
      <Notice title="What customers will see">
        Only the offer for the delivery destination applies. Other orders pay
        the normal delivery fee. Store pickup and locker pickup are excluded.
        Coverage and availability rules still apply.
      </Notice>
      <h3>
        {cards
          ? "Campaign history"
          : `${({ scheduled: "Scheduled campaigns", done: "Ended campaigns", disabled: "Off campaigns" } as Record<string, string>)[view]}`}
      </h3>
      <div className="settings-table-surface">
        <table>
          <thead>
            <tr>
              <th>Campaign</th>
              <th>Status</th>
              <th>Offer / minimum</th>
              <th>Timeframe · Lagos time</th>
              <th>
                <span className="sr-only">Action</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {past
              .filter((r) => cards || lifecycle(r) === view)
              .map((row) => (
                <tr key={row.id}>
                  <td>
                    <button
                      className="settings-link"
                      type="button"
                      onClick={() => setEditing(row)}
                    >
                      {text(row.policy_name || "Free delivery")}
                    </button>
                    <span>
                      {text(row.store_code).toUpperCase()} ·{" "}
                      {text(row.channel_code)}
                    </span>
                  </td>
                  <td>
                    {
                      (
                        {
                          done: "Ended",
                          disabled: "Off",
                          scheduled: "Scheduled",
                        } as Record<string, string>
                      )[lifecycle(row)]
                    }
                  </td>
                  <td>
                    {offerLabel(row)}
                    <span>{money(row.threshold_amount)} and above</span>
                  </td>
                  <td>
                    {lagosDate(row.effective_from)} →{" "}
                    {lagosDate(row.effective_to)}
                  </td>
                  <td className="settings-row-action">
                    <button
                      className="settings-link"
                      onClick={() => setEditing(row)}
                      type="button"
                    >
                      Open →
                    </button>
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
      {editing ? (
        <CampaignForm
          key={text(editing.id)}
          seed={editing}
          rows={allRows}
          meta={meta}
          saving={saving}
          error={error}
          canEdit={canEdit}
          onClose={() => setEditing(null)}
          onSave={onSave}
        />
      ) : null}
    </div>
  );
}
function CampaignForm({
  seed,
  rows,
  meta,
  saving,
  error,
  canEdit,
  onClose,
  onSave,
}: {
  seed: RecordData;
  rows: RecordData[];
  meta: RecordData;
  saving: boolean;
  error?: string;
  canEdit: boolean;
  onClose: () => void;
  onSave: (p: RecordData) => Promise<unknown>;
}) {
  const id = useId();
  const [draft, setDraft] = useState<RecordData>({
    destination_scope: "lagos",
    discount_percent: "100.00",
    subtotal_basis:
      seed.id === "__new__" ? "after_discounts" : "legacy_fallback",
    end_exclusive: seed.id === "__new__",
    ...seed,
  });
  const [offerType, setOfferType] = useState(
    discountPercent(seed) === 100 ? "free" : "percentage",
  );
  const [dirty, setDirty] = useState(false);
  const [validation, setValidation] = useState("");
  const set = (key: string, v: unknown) => {
    setDraft((s) => ({ ...s, [key]: v }));
    setDirty(true);
    setValidation("");
  };
  const newPolicy = seed.id === "__new__";
  const [starts, setStarts] = useState(dateInput(seed.effective_from)),
    [ends, setEnds] = useState(dateInput(seed.effective_to));
  const candidate = {
    ...draft,
    effective_from: datePayload(starts, seed.effective_from),
    effective_to: datePayload(ends, seed.effective_to),
  };
  const conflicts = draft.is_enabled
    ? rows.filter(
        (r) =>
          r.id !== seed.id && r.is_enabled && offerWindowsOverlap(candidate, r),
      )
    : [];
  const discount = offerType === "free" ? 100 : Number(draft.discount_percent);
  const threshold = Number(draft.threshold_amount);
  const datesValid = !starts || !ends || starts < ends;
  const valid =
    !!text(draft.policy_name).trim() &&
    !!draft.store_code &&
    (!newPolicy || !!draft.channel_code) &&
    Number.isFinite(threshold) &&
    threshold > 0 &&
    datesValid &&
    conflicts.length === 0 &&
    Number.isFinite(discount) &&
    discount > 0 &&
    (offerType === "free" || discount < 100);
  const close = () => {
    if (
      !saving &&
      (!dirty || window.confirm("Discard your unsaved Settings changes?"))
    )
      onClose();
  };
  return (
    <SettingsDrawer
      title={newPolicy ? "Add delivery campaign" : "Edit delivery campaign"}
      subtitle="Choose the area, offer and qualifying order value."
      onClose={onClose}
      dirty={dirty}
      busy={saving}
      closeLabel="Close delivery campaign"
      footer={
        <>
          <span className="settings-footer-note">
            {conflicts.length
              ? "Resolve the overlap to save."
              : draft.is_enabled
                ? starts &&
                  new Date(`${starts}:00+01:00`).getTime() > Date.now()
                  ? "Saves On · Starts at the selected time."
                  : "Saving affects new checkout quotes."
                : "Saved Off; enable when ready."}{" "}
            Existing order charges stay the same.
          </span>
          <button
            className="settings-action"
            onClick={close}
            disabled={saving}
            type="button"
          >
            Cancel
          </button>
          {canEdit ? (
            <button
              className="settings-action primary"
              type="submit"
              form={id}
              disabled={saving || !valid}
            >
              {saving ? "Saving…" : "Save campaign"}
            </button>
          ) : null}
        </>
      }
    >
      <form
        id={id}
        className="settings-stack delivery-offer-form"
        onSubmit={async (e) => {
          e.preventDefault();
          if (!valid || saving || !canEdit) return;
          try {
            await onSave({
              ...(newPolicy ? {} : { policy_id: seed.id }),
              policy_name: text(draft.policy_name).trim(),
              store_code: draft.store_code,
              channel_code: draft.channel_code,
              is_enabled: draft.is_enabled === true,
              threshold_amount: text(draft.threshold_amount),
              destination_scope: draft.destination_scope,
              discount_percent: String(discount),
              subtotal_basis: draft.subtotal_basis,
              end_exclusive: draft.end_exclusive,
              currency_code: draft.currency_code || "NGN",
              effective_from: datePayload(starts, seed.effective_from),
              effective_to: datePayload(ends, seed.effective_to),
              notes: text(draft.notes) || null,
            });
            onClose();
          } catch {
            /* The server error is displayed and all entries retained. */
          }
        }}
      >
        {error || validation ? (
          <div className="settings-error" role="alert">
            {validation || error}
          </div>
        ) : null}
        <fieldset className="settings-stack" disabled={saving || !canEdit}>
          <label>
            Campaign name
            <input
              value={text(draft.policy_name)}
              required
              onChange={(e) => set("policy_name", e.target.value)}
            />
          </label>
          <div className="settings-grid">
            <SelectField
              label="Store"
              name="store_code"
              choices={options(meta.store_options)}
              value={text(draft.store_code)}
              onChange={(v) => set("store_code", v)}
            />
            <SelectField
              label="Channel"
              name="channel_code"
              choices={options(meta.channel_options)}
              value={text(draft.channel_code)}
              onChange={(v) => set("channel_code", v)}
            />
          </div>
          <SelectField
            label="Delivery area"
            name="destination_scope"
            choices={
              options(meta.destination_options).length
                ? options(meta.destination_options)
                : [
                    { value: "lagos", label: "Lagos" },
                    { value: "outside_lagos", label: "Outside Lagos" },
                  ]
            }
            value={destination(draft)}
            onChange={(v) => set("destination_scope", v)}
          />
          <p className="delivery-offer-help">
            {destination(draft) === "lagos"
              ? "Delivery destinations in Lagos."
              : "Nigerian delivery destinations excluding Lagos."}{" "}
            Store pickup and locker pickup are excluded.
          </p>
          <fieldset>
            <legend>Offer type</legend>
            <div className="delivery-offer-types">
              {[
                ["free", "Free delivery"],
                ["percentage", "Percentage off delivery"],
              ].map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  className={`settings-action ${offerType === value ? "is-selected" : ""}`}
                  aria-pressed={offerType === value}
                  onClick={() => {
                    setOfferType(value);
                    if (
                      value === "percentage" &&
                      discountPercent(draft) === 100
                    )
                      set("discount_percent", "30");
                    else setDirty(true);
                  }}
                >
                  {offerType === value ? "●" : "○"} {label}
                </button>
              ))}
            </div>
          </fieldset>
          <div
            className={`settings-grid ${offerType === "free" ? "delivery-offer-full" : ""}`}
          >
            {offerType === "percentage" ? (
              <label>
                Delivery discount (%)
                <input
                  type="number"
                  required
                  min="0.01"
                  max="99.99"
                  step="0.01"
                  value={text(draft.discount_percent)}
                  onChange={(e) => set("discount_percent", e.target.value)}
                />
              </label>
            ) : null}
            <label>
              Minimum order value (₦)
              <input
                type="number"
                required
                min="0.01"
                max="9999999999.99"
                step="0.01"
                value={text(draft.threshold_amount)}
                onChange={(e) => set("threshold_amount", e.target.value)}
              />
              <small>{goodsBasis(draft)}</small>
            </label>
          </div>

          <div className="settings-grid">
            <label>
              Starts
              <input
                type="datetime-local"
                value={starts}
                onChange={(e) => {
                  setStarts(e.target.value);
                  setDirty(true);
                }}
              />
            </label>
            <label>
              Ends
              <input
                type="datetime-local"
                value={ends}
                aria-invalid={!datesValid}
                onChange={(e) => {
                  setEnds(e.target.value);
                  setDirty(true);
                }}
              />
            </label>
          </div>
          {!datesValid ? (
            <p className="settings-error" role="alert">
              The end time must be later than the start time.
            </p>
          ) : null}
          <p>
            All dates use Lagos time (WAT, UTC+1), including when working from
            another timezone.{" "}
            {draft.end_exclusive
              ? "Normal fees resume at Ends. To include a full final day, use 00:00 the following morning."
              : "This existing campaign retains its original inclusive end time."}
          </p>
          <fieldset>
            <legend>Campaign status</legend>
            <div className="settings-form-actions">
              {[true, false].map((on) => (
                <button
                  key={String(on)}
                  type="button"
                  className={`settings-action ${draft.is_enabled === on ? "primary" : ""}`}
                  aria-pressed={draft.is_enabled === on}
                  onClick={() => set("is_enabled", on)}
                >
                  {on ? "On" : "Off"}
                </button>
              ))}
            </div>
          </fieldset>
          {conflicts.length ? (
            <Notice
              warning
              title={`An ${destination(draft) === "outside_lagos" ? "outside-Lagos" : "Lagos"} offer overlaps these dates`}
            >
              <p>{conflicts.map((r) => text(r.policy_name)).join(", ")}</p>
              <p>
                Edit that campaign or choose other dates. Offers for the other
                region stay unchanged.
              </p>
            </Notice>
          ) : (
            <Notice title="What customers will pay">
              <p>
                At {money(threshold)}:{" "}
                {offerType === "free"
                  ? "customer delivery fee is ₦0."
                  : `₦12,000 delivery → ${money((12000 * (100 - discount)) / 100)}.`}
              </p>
              <p>
                Below the minimum: normal delivery fee. The other region’s offer
                stays separately scheduled.
              </p>
            </Notice>
          )}

          <label>
            Notes (optional)
            <textarea
              rows={3}
              value={text(draft.notes)}
              onChange={(e) => set("notes", e.target.value)}
            />
          </label>
        </fieldset>
      </form>
    </SettingsDrawer>
  );
}
