import { useId, useState } from "react";
import {
  Notice,
  PanelHeading,
  SelectField,
  SettingsDrawer,
  options,
  text,
  type RecordData,
} from "./SettingsUI";

type Props = {
  rows: Array<RecordData & { id: string }>;
  summary?: RecordData;
  meta?: RecordData;
  search: string;
  saving: boolean;
  error?: string;
  canEdit: boolean;
  onSearchChange: (v: string) => void;
  onSave: (p: RecordData) => Promise<unknown>;
  onImport: (p: RecordData) => Promise<unknown>;
  onBootstrap: () => Promise<unknown>;
};
export function CoverageDirectory({
  rows,
  summary = {},
  meta = {},
  search,
  saving,
  error,
  canEdit,
  onSearchChange,
  onSave,
  onImport,
  onBootstrap,
}: Props) {
  const [selected, setSelected] = useState<RecordData | null>(null),
    [importing, setImporting] = useState(false);
  return (
    <div className="settings-ui settings-stack">
      <PanelHeading
        title="Coverage"
        copy="Keep checkout visibility, delivery support and reference geography separate."
        action={
          canEdit ? (
            <button
              className="settings-action"
              type="button"
              onClick={() => setImporting(true)}
            >
              Import geography
            </button>
          ) : null
        }
      />
      <div className="settings-metrics">
        <span>
          <strong>{text(summary.delivery_area_count || 0)}</strong> delivery
          areas
        </span>
        <span>
          <strong>{text(summary.coverage_row_count || 0)}</strong> saved
          coverage rows
        </span>
        <span>
          <strong>{text(summary.reference_lga_count || 0)}</strong> reference
          LGAs
        </span>
      </div>
      <label>
        Search coverage
        <input
          value={search}
          onChange={(e) => onSearchChange(e.target.value)}
          placeholder="Search store, area, state or LGA"
        />
      </label>
      <Notice title="Shown does not always mean deliverable">
        A location still needs supported delivery, an allowed option and a valid
        price. Mapping a reference LGA alone is not a delivery promise.
      </Notice>
      <div className="settings-table-surface">
        <table>
          <thead>
            <tr>
              <th>Location / store</th>
              <th>State</th>
              <th>Mapped area</th>
              <th>Checkout</th>
              <th>Delivery support</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <td>
                  <strong>
                    {text(
                      row.reference_lga_name ||
                        row.delivery_area_label ||
                        "Unnamed location",
                    )}
                  </strong>
                  <span>
                    {text(row.store_code).toUpperCase()} ·{" "}
                    {text(row.mapping_scope).replaceAll("_", " ")}
                  </span>
                </td>
                <td>{text(row.state_name || row.state_code)}</td>
                <td>
                  {text(
                    row.delivery_area_label ||
                      row.delivery_area_code ||
                      "Not mapped",
                  )}
                </td>
                <td>{row.visible ? "Shown" : "Hidden"}</td>
                <td>{row.serviceable ? "Supported" : "Not supported"}</td>
                <td>
                  <button
                    className="settings-link"
                    type="button"
                    onClick={() => setSelected(row)}
                  >
                    {canEdit ? "Edit" : "View"} →
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!rows.length ? <p>No locations match this search.</p> : null}
      </div>
      <p className="settings-count">Showing {rows.length} matching locations</p>
      {selected ? (
        <CoverageForm
          key={text(selected.id)}
          row={selected}
          meta={meta}
          saving={saving}
          error={error}
          canEdit={canEdit}
          onClose={() => setSelected(null)}
          onSave={onSave}
        />
      ) : null}
      {importing ? (
        <GeographyImport
          summary={summary}
          saving={saving}
          error={error}
          onClose={() => setImporting(false)}
          onImport={onImport}
          onBootstrap={onBootstrap}
        />
      ) : null}
    </div>
  );
}
function CoverageForm({
  row,
  meta,
  saving,
  error,
  canEdit,
  onClose,
  onSave,
}: {
  row: RecordData;
  meta: RecordData;
  saving: boolean;
  error?: string;
  canEdit: boolean;
  onClose: () => void;
  onSave: (p: RecordData) => Promise<unknown>;
}) {
  const id = useId();
  const [visible, setVisible] = useState(!!row.visible),
    [supported, setSupported] = useState(!!row.serviceable),
    [area, setArea] = useState(text(row.delivery_area_code)),
    [note, setNote] = useState(text(row.source_note)),
    [dirty, setDirty] = useState(false);
  const areas = ((meta.delivery_area_options || []) as RecordData[])
    .filter(
      (a) =>
        a.store_code === row.store_code &&
        (!row.state_code || a.state_code === row.state_code),
    )
    .map((a) => ({
      value: text(a.delivery_area_code),
      label: text(a.delivery_area_label),
    }));
  return (
    <SettingsDrawer
      title="Edit area visibility"
      subtitle="Visibility, mapping and delivery support stay separate."
      onClose={onClose}
      dirty={dirty}
      busy={saving}
      footer={
        <>
          <span className="settings-footer-note">
            New checkout options may be affected.
          </span>
          <button
            className="settings-action"
            type="button"
            disabled={saving}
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
              type="submit"
              form={id}
              disabled={saving || !area}
            >
              {saving ? "Saving…" : "Save changes"}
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
          if (!area || saving || !canEdit) return;
          try {
            await onSave({
              store_code: row.store_code,
              delivery_area_code: area,
              ...(row.reference_lga_code
                ? { reference_lga_code: row.reference_lga_code }
                : {}),
              visible,
              serviceable: supported,
              source_note: note,
            });
            onClose();
          } catch {
            /* Retain entered details. */
          }
        }}
      >
        {error ? (
          <div className="settings-error" role="alert">
            {error}
          </div>
        ) : null}
        <Notice
          title={`${text(row.reference_lga_name || row.delivery_area_label)} · ${text(row.store_code).toUpperCase()}`}
        >
          {text(row.state_name || row.state_code)}. Existing orders retain their
          recorded details.
        </Notice>
        <fieldset disabled={saving || !canEdit} className="settings-stack">
          {row.reference_lga_code ? (
            <SelectField
              label="Mapped delivery area"
              name="delivery_area_code"
              choices={areas}
              value={area}
              onChange={(v) => {
                setArea(v);
                setDirty(true);
              }}
            />
          ) : (
            <p>
              Delivery area:{" "}
              {text(row.delivery_area_label || row.delivery_area_code)}
            </p>
          )}
          <SelectField
            label="Checkout visibility"
            name="visible"
            choices={[
              { value: "true", label: "Shown" },
              { value: "false", label: "Hidden" },
            ]}
            value={String(visible)}
            onChange={(v) => {
              setVisible(v === "true");
              setDirty(true);
            }}
          />
          <SelectField
            label="Delivery support"
            name="serviceable"
            choices={[
              { value: "true", label: "Supported" },
              { value: "false", label: "Not supported" },
            ]}
            value={String(supported)}
            onChange={(v) => {
              setSupported(v === "true");
              setDirty(true);
            }}
          />
          <label>
            Change note (optional)
            <textarea
              rows={3}
              value={note}
              onChange={(e) => {
                setNote(e.target.value);
                setDirty(true);
              }}
            />
          </label>
        </fieldset>
        <Notice title="What customers will see">
          {visible ? "This area remains visible" : "This area is hidden"} for
          eligible options. Availability still depends on destination, delivery
          rules and a valid price.
        </Notice>
      </form>
    </SettingsDrawer>
  );
}
export function validateGeography(raw: string): {
  payload?: RecordData;
  error?: string;
  states: number;
  lgas: number;
} {
  try {
    const p = JSON.parse(raw);
    if (
      !p ||
      typeof p !== "object" ||
      Array.isArray(p) ||
      !Array.isArray(p.states) ||
      !Array.isArray(p.lgas) ||
      (!p.states.length && !p.lgas.length)
    )
      throw Error(
        "Choose a JSON file containing states and lgas arrays with at least one entry.",
      );
    if (
      p.states.some(
        (r: RecordData) =>
          !r || typeof r !== "object" || !r.state_code || !r.state_name,
      ) ||
      p.lgas.some(
        (r: RecordData) =>
          !r ||
          typeof r !== "object" ||
          !r.state_code ||
          !r.lga_code ||
          !r.lga_name,
      )
    )
      throw Error(
        "Some entries are missing a state code, state name, LGA code or LGA name.",
      );
    return { payload: p, states: p.states.length, lgas: p.lgas.length };
  } catch (e) {
    return {
      error:
        e instanceof SyntaxError
          ? "This is not valid JSON. Choose the official geography file or correct the structured data."
          : e instanceof Error
            ? e.message
            : "Cannot read this file.",
      states: 0,
      lgas: 0,
    };
  }
}
function GeographyImport({
  summary,
  saving,
  error,
  onClose,
  onImport,
  onBootstrap,
}: {
  summary: RecordData;
  saving: boolean;
  error?: string;
  onClose: () => void;
  onImport: (p: RecordData) => Promise<unknown>;
  onBootstrap: () => Promise<unknown>;
}) {
  const [raw, setRaw] = useState(""),
    [fileError, setFileError] = useState(""),
    [fileName, setFileName] = useState("");
  const preview = validateGeography(raw);
  return (
    <SettingsDrawer
      title="Import reference geography"
      subtitle="Preview reference data before importing."
      onClose={onClose}
      dirty={!!raw}
      busy={saving}
      footer={
        <>
          <span className="settings-footer-note">
            Reference data does not create prices.
          </span>
          <button
            className="settings-action primary"
            type="button"
            disabled={saving || !preview.payload}
            onClick={async () => {
              if (!preview.payload) return;
              try {
                await onImport(preview.payload);
                onClose();
              } catch {
                /* Keep data for correction. */
              }
            }}
          >
            {saving ? "Importing…" : "Import reference data"}
          </button>
        </>
      }
    >
      <div className="settings-stack">
        <Notice title="Reference geography only">
          Import state and LGA reference data. This does not enable checkout
          areas or create delivery prices.
        </Notice>
        {error || fileError ? (
          <div className="settings-error" role="alert">
            {fileError || error}
          </div>
        ) : null}
        <label className="settings-upload">
          Select the official geography JSON file
          <input
            type="file"
            accept=".json,application/json"
            disabled={saving}
            onChange={async (e) => {
              const file = e.target.files?.[0];
              if (!file) return;
              setFileError("");
              try {
                if (file.size > 5_000_000)
                  throw Error("Choose a JSON file smaller than 5 MB.");
                const content = await file.text();
                setRaw(content);
                setFileName(file.name);
              } catch (err) {
                setRaw("");
                setFileError(
                  err instanceof Error
                    ? err.message
                    : "Cannot read the selected file.",
                );
              }
            }}
          />
        </label>
        <section className="settings-stack">
          <h3>Preview before import</h3>
          {raw ? (
            preview.error ? (
              <p role="alert" className="settings-error">
                {preview.error}
              </p>
            ) : (
              <Notice title={fileName || "Pasted reference data"}>
                {preview.states} state/FCT entries · {preview.lgas} LGAs. Server
                validation also runs before the import is accepted.
              </Notice>
            )
          ) : (
            <p>
              A selected file will show state/LGA counts and invalid entries
              here.
            </p>
          )}
        </section>
        <p>
          Current catalogue: {text(summary.reference_state_count || 0)}{" "}
          state/FCT entries · {text(summary.reference_lga_count || 0)} LGAs
        </p>
        <details>
          <summary>Advanced · Paste JSON or refresh states</summary>
          <div className="settings-stack">
            <label>
              Structured geography data
              <textarea
                rows={8}
                value={raw}
                disabled={saving}
                onChange={(e) => {
                  setRaw(e.target.value);
                  setFileName("");
                }}
                placeholder={'{"states":[],"lgas":[]}'}
              />
            </label>
            <button
              className="settings-action"
              disabled={saving}
              type="button"
              onClick={() => void onBootstrap().catch(() => {})}
            >
              Refresh reference states
            </button>
          </div>
        </details>
      </div>
    </SettingsDrawer>
  );
}
