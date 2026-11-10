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
  text(row.lifecycle_status) ||
  (!row.is_enabled
    ? "disabled"
    : row.effective_to &&
        new Date(text(row.effective_to)).getTime() <= Date.now()
      ? "done"
      : row.effective_from &&
          new Date(text(row.effective_from)).getTime() > Date.now()
        ? "scheduled"
        : "active");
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
  const active = rows.filter((r) => lifecycle(r) === "active"),
    past = rows.filter((r) => lifecycle(r) !== "active");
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
  });
  return (
    <div className="settings-ui settings-stack">
      <PanelHeading
        title="Free delivery"
        copy="Set the threshold and dates. See exactly who qualifies."
        action={
          canEdit ? (
            <button
              className="settings-action primary"
              type="button"
              disabled={!storeOptions.length || !channelOptions.length} onClick={() => setEditing(seed())}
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
      {view === "active"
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
                    <span className="settings-status ready">Active</span>
                  </h3>
                  <p>
                    {text(row.store_code).toUpperCase()} ·{" "}
                    {text(row.channel_code)}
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
                  <p>Eligible basket total</p>
                  <div className="settings-campaign-total">
                    {money(row.threshold_amount)}
                  </div>
                  <p>
                    and above · after discounts · eligible Lagos delivery only
                  </p>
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
                <strong>At the threshold: free Lagos delivery.</strong>
                <p>Interstate delivery keeps its usual charge.</p>
              </div>
            </section>
          ))
        : null}
      {view === "active" && !active.length ? (
        <Notice title="No matching active campaign">
          {search
            ? "Try another search or select a status above."
            : "Check scheduled and previous campaigns before adding a new one."}
        </Notice>
      ) : null}
      <Notice title="What customers will see">
        The discounted basket subtotal is used when the storefront provides it,
        otherwise the subtotal. A discount below the threshold returns the usual
        fee. Coverage and availability rules still apply.
      </Notice>
      <h3>
        {view === "active"
          ? "Campaign history"
          : `${({ scheduled: "Scheduled campaigns", done: "Ended campaigns", disabled: "Off campaigns" } as Record<string, string>)[view]}`}
      </h3>
      <div className="settings-table-surface">
        <table>
          <thead>
            <tr>
              <th>Campaign</th>
              <th>Status</th>
              <th>Threshold</th>
              <th>Timeframe · Lagos time</th>
              <th>
                <span className="sr-only">Action</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {past
              .filter((r) => view === "active" || lifecycle(r) === view)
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
                  <td>{money(row.threshold_amount)}</td>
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
  const [draft, setDraft] = useState({ ...seed });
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
  const replaced = rows.filter(
    (r) =>
      r.id !== seed.id &&
      r.is_enabled &&
      r.store_code === draft.store_code &&
      r.channel_code === draft.channel_code,
  );
  const threshold = Number(draft.threshold_amount);
  const datesValid = !starts || !ends || starts < ends;
  const valid =
    !!text(draft.policy_name).trim() &&
    !!draft.store_code &&
    !!draft.channel_code &&
    Number.isFinite(threshold) &&
    threshold > 0 &&
    datesValid;
  const close = () => {
    if (
      !saving &&
      (!dirty || window.confirm("Discard your unsaved Settings changes?"))
    )
      onClose();
  };
  return (
    <SettingsDrawer
      title={
        newPolicy ? "Add free-delivery campaign" : "Edit free-delivery campaign"
      }
      subtitle="Threshold and dates for eligible Lagos delivery."
      onClose={onClose}
      dirty={dirty}
      busy={saving}
      closeLabel="Close free delivery policy"
      footer={
        <>
          <span className="settings-footer-note">
            {draft.is_enabled
              ? "Saving affects new checkout quotes."
              : "Saved Off; enable when ready."}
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
              {saving ? "Saving…" : "Save free delivery policy"}
            </button>
          ) : null}
        </>
      }
    >
      <form
        id={id}
        className="settings-stack"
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
            Policy name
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
          <fieldset>
            <legend>Status</legend>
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
          <label>
            Threshold
            <input
              type="number"
              min="0.01"
              step="0.01"
              required
              value={text(draft.threshold_amount)}
              onChange={(e) => set("threshold_amount", e.target.value)}
            />
            <small>After-discount basket total (₦). Lagos delivery only.</small>
          </label>
          <SelectField
            label="Currency"
            name="currency_code"
            value={text(draft.currency_code || "NGN")}
            choices={
              options(meta.currency_options).length
                ? options(meta.currency_options)
                : [{ value: "NGN", label: "NGN" }]
            }
            onChange={(v) => set("currency_code", v)}
          />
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
            another timezone.
          </p>
          <label>
            Notes (optional)
            <textarea
              rows={3}
              value={text(draft.notes)}
              onChange={(e) => set("notes", e.target.value)}
            />
          </label>
        </fieldset>
        {draft.is_enabled && replaced.length ? (
          <Notice
            warning
            title="This replaces the current enabled campaign immediately"
          >
            {replaced.map((r) => text(r.policy_name)).join(", ")} will be turned
            off when you save, even if this campaign starts in the future.{" "}
            {starts && new Date(`${starts}:00+01:00`).getTime() > Date.now()
              ? "There will be a gap until the new start time."
              : ""}
          </Notice>
        ) : (
          <Notice title="What saving does">
            {draft.is_enabled
              ? "Applies this threshold and timeframe to new eligible quotes."
              : "Keeps this campaign Off. Any current enabled campaign stays in place."}{" "}
            Existing order charges and campaign history are preserved.
          </Notice>
        )}
      </form>
    </SettingsDrawer>
  );
}
