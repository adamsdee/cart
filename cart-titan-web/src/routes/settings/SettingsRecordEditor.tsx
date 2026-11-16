import { useId, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../shared/api/client";
import { useAuth } from "../../shared/auth/AuthContext";
import { titleCase } from "../../shared/formatting/format";
import {
  CheckChoices,
  History,
  Notice,
  SelectField,
  SettingsDrawer,
  options,
  text,
  type RecordData,
} from "./SettingsUI";

type Section =
  | "providers"
  | "deliveryRules"
  | "fallbackRules"
  | "sameDayPolicies"
  | "integrations";
type Props = {
  section: Section;
  detail?: RecordData;
  meta?: RecordData;
  isNew: boolean;
  loading: boolean;
  saving: boolean;
  error?: string;
  canEdit: boolean;
  onClose: () => void;
  onSave: (body: RecordData) => void;
  onSubmit: () => void;
  onApprove: () => void;
  onReject: (reason: string) => void;
  onUpload?: (data: FormData) => Promise<unknown>;
  onRemoveContract?: (id: string) => Promise<unknown>;
};
export function SettingsRecordEditor(props: Props) {
  if (props.loading || (!props.isNew && !props.detail))
    return (
      <SettingsDrawer
        title="Settings detail"
        subtitle="Loading the selected record"
        onClose={props.onClose}
      >
        <p role={props.error ? "alert" : "status"}>
          {props.error || "Loading detail…"}
        </p>
      </SettingsDrawer>
    );
  return <RecordForm {...props} />;
}
function RecordForm({
  section,
  detail = {},
  meta = {},
  isNew,
  saving,
  error,
  canEdit,
  onClose,
  onSave,
  onSubmit,
  onApprove,
  onReject,
  onUpload,
  onRemoveContract,
}: Props) {
  const { user } = useAuth();
  const formId = useId();
  const [draft, setDraft] = useState<RecordData>(() => ({ ...detail }));
  const [dirty, setDirty] = useState(false);
  const [localError, setLocalError] = useState("");
  const [reason, setReason] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [note, setNote] = useState("");
  const [uploadKey, setUploadKey] = useState(0);
  const geography = useQuery({
    queryKey: ["settings", "coverage", "meta"],
    enabled: section === "fallbackRules" && isNew,
    queryFn: () => api<RecordData>("/settings/coverage/meta"),
  });
  const set = (key: string, value: unknown) => {
    setDraft((v) => ({ ...v, [key]: value }));
    setDirty(true);
    setLocalError("");
  };
  const value = (key: string, fallback = "") => text(draft[key] ?? fallback);
  const strings = (key: string) =>
    Array.isArray(draft[key]) ? (draft[key] as string[]) : [];
  const input = (
    label: string,
    key: string,
    required = false,
    type = "text",
  ) => (
    <label>
      {label}
      <input
        name={key}
        type={type}
        value={value(key)}
        required={required}
        onChange={(e) => set(key, e.target.value)}
      />
    </label>
  );
  const select = (
    label: string,
    key: string,
    optionKey: string,
    fallback = "",
    blank = false,
  ) => (
    <SelectField
      label={label}
      name={key}
      value={value(key, fallback)}
      choices={options(meta[optionKey])}
      onChange={(v) => set(key, v)}
      required={!blank}
      blank={blank}
    />
  );
  const notes = (key = "source_note") => (
    <label className="settings-span">
      Change note (optional)
      <textarea
        rows={3}
        name={key}
        value={value(key)}
        onChange={(e) => set(key, e.target.value)}
      />
    </label>
  );
  const amount = (
    <label>
      Customer charge (₦)
      <input
        name="customer_charge_amount"
        type="number"
        min="0"
        max="9999999999.99"
        step="0.01"
        required
        value={value("customer_charge_amount")}
        onChange={(e) => set("customer_charge_amount", e.target.value)}
      />
    </label>
  );
  const status = text(detail.approval_status);
  const availability = (detail.availability || {}) as RecordData;
  const automaticPartnerApproval = section === "providers" && (detail.approval_required === false || (isNew && meta.approval_required === false));
  const approvalSection = (section === "providers" && !automaticPartnerApproval) || section === "integrations";
  const missing = Array.isArray(detail.missing_fields)
    ? (detail.missing_fields as string[])
    : [];
  const approver = Boolean(
    user?.permissions.some(
      (p) =>
        p === "admin.settings" ||
        (section === "providers" && p === "provider.settings.approve"),
    ),
  );
  const ownSubmission =
    !!user?.email && detail.submitted_for_approval_by === user.email;
  const reviewable =
    availability.can_approve ?? (!status || status === "pending_approval");
  const canReview =
    !isNew && approver && !ownSubmission && Boolean(reviewable) && !dirty;
  const titles = {
    providers: isNew
      ? "Add delivery partner"
      : text(detail.provider_name || "Delivery partner"),
    deliveryRules: "Edit delivery rule",
    fallbackRules: isNew ? "Add fallback rule" : "Edit fallback rule",
    sameDayPolicies: "Edit same-day schedule",
    integrations: isNew ? "Add connection record" : "Edit connection record",
  };
  const subtitle = {
    providers: "Keep operating details and assignment readiness clear.",
    deliveryRules: "Set the customer charge and availability for this area.",
    fallbackRules: "Used only when an exact delivery area cannot be resolved.",
    sameDayPolicies: "Choose delivery days and the store's local cutoff.",
    integrations: "Document setup without claiming a live connection.",
  };
  const submit = () => {
    setLocalError("");
    const pick = (keys: string[]) =>
      Object.fromEntries(keys.map((k) => [k, draft[k] ?? null]));
    if (section === "providers") {
      onSave({
        ...pick([
          "provider_name",
          "contact_name",
          "contact_phone",
          "contact_email",
          "office_address",
          "notes",
        ]),
        provider_mode: value("provider_mode", "manual_update"),
        service_codes: strings("service_codes"),
        coverage_codes: strings("coverage_codes"),
        fulfillment_method_codes: strings("fulfillment_method_codes"),
        ...(draft.is_active !== undefined
          ? { is_active: draft.is_active }
          : {}),
        ...(draft.default_cost_policy !== undefined
          ? { default_cost_policy: draft.default_cost_policy }
          : {}),
        ...(isNew && value("provider_code")
          ? { provider_code: value("provider_code") }
          : {}),
      });
    } else if (section === "integrations") {
      const purpose = value(
        "purpose_code",
        options(meta.purpose_options)[0]?.value,
      );
      const purposeLabel =
        options(meta.purpose_options).find((o) => o.value === purpose)?.label ||
        value("purpose_label");
      const code =
        value("connection_code") ||
        value("connection_name")
          .trim()
          .toLowerCase()
          .replace(/[^a-z0-9]+/g, "_")
          .replace(/^_|_$/g, "");
      if (isNew && !code) {
        setLocalError("Enter a connection name containing letters or numbers.");
        return;
      }
      onSave({
        connection_name: value("connection_name"),
        ...(isNew ? { connection_code: code } : {}),
        store_code: value("store_code", options(meta.store_options)[0]?.value),
        purpose_code: purpose,
        purpose_label:
          draft.purpose_code === undefined
            ? value("purpose_label", purposeLabel)
            : purposeLabel,
        update_method: value(
          "update_method",
          options(meta.update_method_options)[0]?.value,
        ),
        status_code: value("status_code", "draft"),
        backend_secret_configured: draft.backend_secret_configured === true,
        integration_enabled: draft.integration_enabled === true,
        provider_code: draft.provider_code ?? null,
        notes: draft.notes ?? null,
        ...(draft.last_checked_at !== undefined
          ? { last_checked_at: draft.last_checked_at }
          : {}),
      });
    } else if (section === "sameDayPolicies") {
      if (!strings("weekday_numbers").length) {
        setLocalError("Choose at least one delivery day.");
        return;
      }
      onSave({
        cutoff_time_local: value("cutoff_time_local"),
        weekday_numbers: strings("weekday_numbers").map(Number),
        source_note: draft.source_note ?? null,
      });
    } else {
      const n = Number(value("customer_charge_amount"));
      if (!value("customer_charge_amount") || !Number.isFinite(n) || n < 0) {
        setLocalError("Enter a valid non-negative customer charge.");
        return;
      }
      const payload: RecordData = {
        customer_charge_amount: n.toFixed(2),
        source_note: draft.source_note ?? null,
      };
      if (section === "deliveryRules") {
        payload.is_allowed = draft.is_allowed !== false;
        if (draft.priority !== undefined)
          payload.priority = Number(draft.priority);
      } else {
        payload.requires_unresolved_area = true;
        if (isNew) {
          const scope = value("scope_type", "state");
          Object.assign(payload, {
            store_code: value("store_code"),
            scope_type: scope,
            fulfillment_method_code: "delivery",
            service_level_code: value(
              "service_level_code",
              options(meta.service_level_options)[0]?.value,
            ),
            currency_code: "NGN",
            state_code: scope === "state" ? value("state_code") : null,
            geopolitical_zone_code:
              scope === "zone" ? value("geopolitical_zone_code") : null,
          });
        }
      }
      onSave(payload);
    }
  };
  return (
    <SettingsDrawer
      title={titles[section]}
      subtitle={subtitle[section]}
      onClose={onClose}
      dirty={dirty || !!file || !!note}
      busy={saving}
      footer={
        <>
          <span className="settings-footer-note">
            {approvalSection
              ? "Saving a draft requires a separate approval."
              : "Applies to new quotes; order history is retained."}
          </span>
          <button
            className="settings-action"
            disabled={saving}
            type="button"
            onClick={() => {
              if (
                !dirty ||
                window.confirm("Discard your unsaved Settings changes?")
              )
                onClose();
            }}
          >
            Cancel
          </button>
          {canEdit ? (
            <button
              className="settings-action primary"
              form={formId}
              type="submit"
              disabled={saving}
            >
              {saving
                ? "Saving…"
                : automaticPartnerApproval ? "Save partner"
                : approvalSection
                  ? section === "integrations" && !isNew
                    ? "Save record"
                    : "Save draft"
                  : "Save changes"}
            </button>
          ) : null}
        </>
      }
    >
      <div className="settings-stack">
        {error || localError ? (
          <div className="settings-error" role="alert">
            {localError || error}
          </div>
        ) : null}
        {!isNew && approvalSection ? (
          <Notice
            title={`${titleCase(status || "Record")} · ${section === "providers" ? (detail.is_assignable ? "Ready to assign" : "Not ready to assign") : "Recorded information"}`}
          >
            {section === "providers"
              ? detail.is_active === false
                ? "This partner is inactive. Active status, approval and completed details are all required for assignment."
                : missing.length
                  ? `Complete ${missing.length} details: ${missing.map(titleCase).join(" · ")}.`
                  : "Approval and completed partner details are both required for assignment."
              : "Saving or approving it does not test the connection, change credentials, or control live provider activity."}
          </Notice>
        ) : null}
        <form
          id={formId}
          className="settings-stack"
          onSubmit={(e) => {
            e.preventDefault();
            if (!saving && canEdit) submit();
          }}
        >
          <fieldset className="settings-stack" disabled={saving || !canEdit}>
            {section === "providers" ? (
              <>
                <div className="settings-grid">
                  {input("Partner name", "provider_name", true)}
                  {select(
                    "Dispatch updates",
                    "provider_mode",
                    "provider_mode_options",
                    "manual_update",
                  )}
                </div>
                {input("Contact name", "contact_name")}
                <div className="settings-grid">
                  {input("Contact phone", "contact_phone", false, "tel")}
                  {input("Contact email", "contact_email", false, "email")}
                </div>
                <label>
                  Office address
                  <textarea
                    rows={2}
                    value={value("office_address")}
                    onChange={(e) => set("office_address", e.target.value)}
                  />
                </label>
                <CheckChoices
                  label="Services"
                  choices={options(meta.service_code_options)}
                  values={strings("service_codes")}
                  onChange={(v) => set("service_codes", v)}
                />
                <CheckChoices
                  label="Fulfilment"
                  choices={options(meta.fulfillment_method_options)}
                  values={strings("fulfillment_method_codes")}
                  onChange={(v) => set("fulfillment_method_codes", v)}
                />
                <CheckChoices
                  label="Operating coverage"
                  choices={options(meta.coverage_code_options)}
                  values={strings("coverage_codes")}
                  onChange={(v) => set("coverage_codes", v)}
                />
                <Notice title={automaticPartnerApproval ? "Complete details for assignment" : "Save a draft, then finish setup"}>
                  A contact name, office address, email or phone, services,
                  coverage and fulfilment methods are needed for assignment.
                  Contracts are optional.
                </Notice>
                <details>
                  <summary>Advanced · Reference, cost policy and notes</summary>
                  <div className="settings-stack">
                    {isNew ? (
                      input("Reference code (optional)", "provider_code")
                    ) : (
                      <p>Reference: {text(detail.provider_code)}</p>
                    )}
                    {select(
                      "Cost policy",
                      "default_cost_policy",
                      "default_cost_policy_options",
                      "provider_quote",
                    )}
                    <label className="settings-role-option">
                      <input
                        type="checkbox"
                        checked={draft.is_active !== false}
                        onChange={(e) => set("is_active", e.target.checked)}
                      />
                      Partner active
                      <small>
                        Inactive partners cannot be assigned. Saving partner
                        changes returns the record to Draft for approval.
                      </small>
                    </label>
                    {!isNew && detail.integration ? (
                      <p>
                        Integration information: pickup{" "}
                        {text(
                          (
                            (detail.integration as RecordData)
                              .pickup as RecordData
                          )?.mode || "none",
                        )}{" "}
                        · delivery{" "}
                        {text(
                          (
                            (detail.integration as RecordData)
                              .delivery as RecordData
                          )?.mode || "none",
                        )}
                        . {text((detail.integration as RecordData).status_note)}
                      </p>
                    ) : null}
                    {notes("notes")}
                  </div>
                </details>
              </>
            ) : null}
            {section === "deliveryRules" || section === "fallbackRules" ? (
              <>
                {!isNew ? (
                  <Notice
                    title={`${text(detail.delivery_area_label || detail.area_label || detail.state_code || detail.geopolitical_zone_code)} · ${text(detail.store_code).toUpperCase()}`}
                  >
                    {titleCase(detail.service_level_code)} ·{" "}
                    {text(detail.currency_code || "NGN")}
                  </Notice>
                ) : null}
                {section === "fallbackRules" && isNew ? (
                  <>
                    <div className="settings-grid">
                      <SelectField
                        label="Store"
                        name="store_code"
                        choices={options(geography.data?.store_options)}
                        value={value("store_code")}
                        onChange={(v) => set("store_code", v)}
                      />
                      {select(
                        "Scope",
                        "scope_type",
                        "scope_type_options",
                        "state",
                      )}
                    </div>
                    {value("scope_type", "state") === "state" ? (
                      <SelectField
                        label="State"
                        name="state_code"
                        value={value("state_code")}
                        choices={options(geography.data?.state_options)}
                        onChange={(v) => set("state_code", v)}
                      />
                    ) : (
                      <SelectField
                        label="Regional zone"
                        name="geopolitical_zone_code"
                        value={value("geopolitical_zone_code")}
                        choices={Array.from(
                          new Set(
                            (
                              (geography.data?.state_options ||
                                []) as RecordData[]
                            ).map((r) => text(r.geopolitical_zone_code)),
                          ),
                        )
                          .filter(Boolean)
                          .map((v) => ({ value: v, label: titleCase(v) }))}
                        onChange={(v) => set("geopolitical_zone_code", v)}
                      />
                    )}
                    {select(
                      "Delivery option",
                      "service_level_code",
                      "service_level_options",
                      options(meta.service_level_options)[0]?.value,
                    )}
                    {geography.isError ? (
                      <p role="alert">{geography.error.message}</p>
                    ) : null}
                  </>
                ) : null}
                {amount}
                {section === "deliveryRules" ? (
                  <SelectField
                    label="Availability"
                    name="is_allowed"
                    value={draft.is_allowed === false ? "false" : "true"}
                    choices={[
                      { value: "true", label: "Allowed" },
                      { value: "false", label: "Blocked" },
                    ]}
                    onChange={(v) => set("is_allowed", v === "true")}
                  />
                ) : (
                  <Notice title="Unresolved areas only">
                    Exact-area rules take precedence. This fallback cannot make
                    an unsupported destination serviceable.
                  </Notice>
                )}
                {notes()}
                {section === "deliveryRules" ? (
                  <details>
                    <summary>Advanced · Priority and effective dates</summary>
                    <div className="settings-stack">
                      <label>
                        Priority
                        <input
                          type="number"
                          step="1"
                          value={value("priority", "100")}
                          onChange={(e) => set("priority", e.target.value)}
                        />
                      </label>
                      <p>
                        Starts: {text(detail.effective_from || "No limit")} ·
                        Ends: {text(detail.effective_to || "No limit")}.
                        Existing effective dates are preserved.
                      </p>
                    </div>
                  </details>
                ) : null}
              </>
            ) : null}
            {section === "sameDayPolicies" ? (
              <>
                <Notice
                  title={`${text(detail.store_code).toUpperCase()} · Same-day delivery`}
                >
                  Cutoff uses {text(detail.timezone_name || "Africa/Lagos")}.
                  Existing policy identity and effective dates are preserved.
                </Notice>
                <label>
                  Order cutoff · local time
                  <input
                    type="time"
                    required
                    value={value("cutoff_time_local")}
                    onChange={(e) => set("cutoff_time_local", e.target.value)}
                  />
                </label>
                <CheckChoices
                  label="Delivery days"
                  values={strings("weekday_numbers").map(String)}
                  choices={options(meta.weekday_options)}
                  onChange={(v) => set("weekday_numbers", v.map(Number))}
                />
                {notes()}
                <Notice title="What customers will see">
                  Same-day availability is limited to the selected days and
                  cutoff, with area coverage and valid pricing still required.
                </Notice>
              </>
            ) : null}
            {section === "integrations" ? (
              <>
                {input("Connection name", "connection_name", true)}
                <div className="settings-grid">
                  {select(
                    "Store",
                    "store_code",
                    "store_options",
                    options(meta.store_options)[0]?.value,
                  )}
                  {select(
                    "Purpose",
                    "purpose_code",
                    "purpose_options",
                    options(meta.purpose_options)[0]?.value,
                  )}
                </div>
                <div className="settings-grid">
                  {select(
                    "Update method",
                    "update_method",
                    "update_method_options",
                    options(meta.update_method_options)[0]?.value,
                  )}
                  {select(
                    "Recorded status",
                    "status_code",
                    "status_options",
                    "draft",
                  )}
                </div>
                {select(
                  "Delivery partner (optional)",
                  "provider_code",
                  "provider_options",
                  "",
                  true,
                )}
                <label className="settings-role-option">
                  <input
                    type="checkbox"
                    checked={draft.backend_secret_configured === true}
                    onChange={(e) =>
                      set("backend_secret_configured", e.target.checked)
                    }
                  />
                  Credentials provisioned (recorded)
                  <small>
                    A record only. Never paste passwords or API keys here.
                  </small>
                </label>
                <label className="settings-role-option">
                  <input
                    type="checkbox"
                    checked={draft.integration_enabled === true}
                    onChange={(e) =>
                      set("integration_enabled", e.target.checked)
                    }
                  />
                  Marked enabled in this record
                  <small>
                    This does not switch the live integration on or off.
                  </small>
                </label>
                <Notice title="What saving does">
                  Creates or updates a draft connection record for separate
                  review. Runtime setup stays in its existing system.
                </Notice>
                <details>
                  <summary>
                    Advanced · Notes, record reference and check time
                  </summary>
                  <div className="settings-stack">
                    {isNew ? (
                      input("Reference code (optional)", "connection_code")
                    ) : (
                      <p>Reference: {text(detail.connection_code)}</p>
                    )}
                    {notes("notes")}
                    <label>
                      Recorded check time (ISO timestamp, optional)
                      <input
                        placeholder="2026-11-10T08:00:00+01:00"
                        value={value("last_checked_at")}
                        onChange={(e) => set("last_checked_at", e.target.value)}
                      />
                    </label>
                  </div>
                </details>
              </>
            ) : null}
          </fieldset>
        </form>
        {automaticPartnerApproval && !isNew ? <p>Partner approval is automatic when saved. Assignment still requires complete details and an active partner.</p> : null}
        {approvalSection && !isNew ? (
          <section className="settings-stack">
            <h3>Record review</h3>
            <p>
              Save your changes before submitting or reviewing. The author
              cannot approve their own change.
            </p>
            {detail.rejection_reason ? (
              <Notice warning title="Returned record">
                {text(detail.rejection_reason)}
              </Notice>
            ) : null}
            <div className="settings-form-actions">
              <button
                className="settings-action"
                type="button"
                disabled={
                  saving ||
                  dirty ||
                  !canEdit ||
                  (section === "providers" && missing.length > 0) ||
                  availability.can_submit === false ||
                  status === "approved" ||
                  status === "pending_approval"
                }
                onClick={onSubmit}
              >
                {section === "integrations"
                  ? "Submit record"
                  : "Submit for approval"}
              </button>
              <button
                className="settings-action"
                type="button"
                disabled={saving || !canReview}
                onClick={onApprove}
              >
                {section === "integrations"
                  ? "Approve record"
                  : "Approve partner"}
              </button>
            </div>
            {canReview ? (
              <div className="settings-grid">
                <label>
                  Reason for rejection
                  <input
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                  />
                </label>
                <button
                  className="settings-action"
                  type="button"
                  disabled={saving || !reason.trim()}
                  onClick={() => onReject(reason.trim())}
                >
                  {section === "integrations"
                    ? "Reject record"
                    : "Reject partner"}
                </button>
              </div>
            ) : null}
            {section === "integrations" ? (
              <p>Detailed record-change history is not currently available.</p>
            ) : null}
          </section>
        ) : null}
        {section === "providers" && !isNew ? (
          <section className="settings-stack">
            <h3>Contracts (optional)</h3>
            {((detail.contracts || []) as RecordData[]).map((c) => (
              <div className="settings-form-actions" key={text(c.id)}>
                <span>{text(c.file_name)}</span>
                {onRemoveContract ? (
                  <button
                    className="settings-link"
                    type="button"
                    disabled={saving}
                    onClick={() =>
                      void onRemoveContract(text(c.id)).catch(() => {})
                    }
                  >
                    Remove
                  </button>
                ) : null}
              </div>
            ))}
            {onUpload ? (
              <form
                className="settings-upload"
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (!file || saving) return;
                  const data = new FormData();
                  data.set("document_file", file);
                  data.set("note", note);
                  try {
                    await onUpload(data);
                    setFile(null);
                    setNote("");
                    setUploadKey((v) => v + 1);
                  } catch {
                    /* Mutation error stays visible, file and note retained. */
                  }
                }}
              >
                <label>
                  Choose contract file
                  <input
                    key={uploadKey}
                    type="file"
                    name="document_file"
                    required
                    disabled={saving}
                    onChange={(e) => setFile(e.target.files?.[0] || null)}
                  />
                </label>
                <label>
                  Upload note (optional)
                  <textarea
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    rows={2}
                  />
                </label>
                <button
                  className="settings-action"
                  type="submit"
                  disabled={saving || !file}
                >
                  Upload contract
                </button>
              </form>
            ) : null}
          </section>
        ) : null}
        {!approvalSection && !isNew ? (
          <History
            entries={
              (detail.price_history || detail.history || []) as RecordData[]
            }
          />
        ) : null}
      </div>
    </SettingsDrawer>
  );
}
