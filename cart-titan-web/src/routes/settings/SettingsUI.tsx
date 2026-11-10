import { useEffect, useId, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";

export type RecordData = Record<string, unknown>;
export type Option = { value: string; label: string };
export const options = (value: unknown): Option[] =>
  Array.isArray(value)
    ? value.map((item) =>
        typeof item === "string"
          ? { value: item, label: item.toUpperCase() }
          : {
              value: String(item.value ?? item.state_code ?? ""),
              label: String(item.label ?? item.state_name ?? item.value ?? ""),
            },
      )
    : [];
export const text = (value: unknown) => String(value ?? "");
export const money = (value: unknown) =>
  value == null || value === ""
    ? "—"
    : `₦${Number(value).toLocaleString("en-NG", { maximumFractionDigits: 2 })}`;
export const lagosDate = (value: unknown) =>
  value
    ? new Date(String(value)).toLocaleString("en-NG", {
        timeZone: "Africa/Lagos",
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })
    : "No limit";
// Campaign times are always Lagos time, independent of the operator's computer.
export const dateInput = (value: unknown) => {
  if (!value || !Number.isFinite(new Date(String(value)).getTime())) return "";
  return new Date(new Date(String(value)).getTime() + 3_600_000)
    .toISOString()
    .slice(0, 16);
};
export const datePayload = (value: string, original: unknown) =>
  value === dateInput(original)
    ? original || null
    : value
      ? new Date(`${value}:00+01:00`).toISOString()
      : null;
export const confirmDiscard = () =>
  !document.querySelector('[data-settings-busy="true"]') &&
  (!document.querySelector('[data-settings-dirty="true"]') ||
    window.confirm("Discard your unsaved Settings changes?"));

export function PanelHeading({
  title,
  copy,
  action,
}: {
  title: string;
  copy: string;
  action?: ReactNode;
}) {
  return (
    <div className="settings-panel-heading">
      <div>
        <h2>{title}</h2>
        <p>{copy}</p>
      </div>
      {action}
    </div>
  );
}
export function Notice({
  title,
  children,
  warning = false,
}: {
  title?: string;
  children: ReactNode;
  warning?: boolean;
}) {
  return (
    <div className={`settings-notice ${warning ? "is-warning" : ""}`}>
      {title ? <strong>{title}</strong> : null}
      <div>{children}</div>
    </div>
  );
}
export function SelectField({
  label,
  name,
  value,
  choices,
  onChange,
  required = true,
  blank = false,
  disabled = false,
}: {
  label: string;
  name: string;
  value: string;
  choices: Option[];
  onChange?: (value: string) => void;
  required?: boolean;
  blank?: boolean;
  disabled?: boolean;
}) {
  const list =
    choices.some((o) => o.value === value) || !value
      ? choices
      : [{ value, label: value }, ...choices];
  return (
    <label>
      {label}
      <select
        name={name}
        value={value}
        onChange={(e) => onChange?.(e.target.value)}
        required={required}
        disabled={disabled}
      >
        {blank || !value ? <option value="">Select…</option> : null}
        {list.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}
export function CheckChoices({
  label,
  values,
  choices,
  onChange,
}: {
  label: string;
  values: string[];
  choices: Option[];
  onChange: (value: string[]) => void;
}) {
  const list = [
    ...choices,
    ...values
      .filter((v) => !choices.some((o) => o.value === v))
      .map((v) => ({ value: v, label: v })),
  ];
  return (
    <fieldset className="settings-choice-group">
      <legend>{label}</legend>
      <div>
        {list.map((o) => (
          <label key={o.value}>
            <input
              type="checkbox"
              checked={values.includes(o.value)}
              onChange={(e) =>
                onChange(
                  e.target.checked
                    ? [...values, o.value]
                    : values.filter((v) => v !== o.value),
                )
              }
            />
            {o.label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
export function History({
  entries,
  title = "Saved changes",
}: {
  entries: RecordData[];
  title?: string;
}) {
  return (
    <details className="settings-history">
      <summary>
        {title} · {entries.length}
      </summary>
      {entries.length ? (
        entries.map((entry, i) => (
          <div key={String(entry.id || i)} className="settings-history-entry">
            <strong>
              {entry.new_amount != null
                ? `${money(entry.previous_amount)} → ${money(entry.new_amount)}`
                : entry.customer_charge_amount != null
                  ? money(entry.customer_charge_amount)
                  : entry.cutoff_time_local
                    ? `Cutoff ${text(entry.cutoff_time_local)}`
                    : "Saved version"}
            </strong>
            <p>
              {text(
                entry.changed_by ||
                  entry.created_by ||
                  entry.source_note ||
                  "Recorded version",
              )}{" "}
              ·{" "}
              {lagosDate(
                entry.changed_at || entry.created_at || entry.effective_from,
              )}
            </p>
          </div>
        ))
      ) : (
        <p>No saved changes in the available history.</p>
      )}
    </details>
  );
}
export function SettingsDrawer({
  title,
  subtitle,
  children,
  footer,
  onClose,
  dirty = false,
  busy = false,
  closeLabel = "Close settings detail",
  label,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer?: ReactNode;
  onClose: () => void;
  dirty?: boolean;
  busy?: boolean;
  closeLabel?: string;
  label?: string;
}) {
  const id = useId();
  const ref = useRef<HTMLElement>(null);
  const previous = useRef<HTMLElement | null>(null);
  const close = () => {
    if (
      !busy &&
      (!dirty || window.confirm("Discard your unsaved Settings changes?"))
    )
      onClose();
  };
  const closeRef = useRef(close);
  closeRef.current = close;
  useEffect(() => {
    previous.current = document.activeElement as HTMLElement;
    const app = document.getElementById("app");
    const wasInert = app?.inert;
    const bodyOverflow = document.body.style.overflow;
    if (app) app.inert = true;
    document.body.style.overflow = "hidden";
    ref.current?.focus();
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        closeRef.current();
      }
      if (e.key !== "Tab") return;
      const nodes = Array.from(
        ref.current?.querySelectorAll<HTMLElement>(
          'button:not(:disabled),input:not(:disabled):not([type="hidden"]),select:not(:disabled),textarea:not(:disabled),summary,[tabindex="0"]',
        ) || [],
      ).filter((n) => n.getClientRects().length);
      const first = nodes[0],
        last = nodes.at(-1);
      if (!first) {
        e.preventDefault();
        return;
      }
      if (
        e.shiftKey &&
        (document.activeElement === first ||
          document.activeElement === ref.current)
      ) {
        e.preventDefault();
        last?.focus();
      } else if (
        !e.shiftKey &&
        (document.activeElement === last ||
          document.activeElement === ref.current)
      ) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("keydown", key);
      if (app) app.inert = wasInert ?? false;
      document.body.style.overflow = bodyOverflow;
      previous.current?.focus();
    };
  }, []);
  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => {
      if (dirty) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  return createPortal(
    <>
      <div className="settings-panel-backdrop" aria-hidden="true" />
      <aside
        ref={ref}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-labelledby={label ? undefined : id}
        aria-label={label}
        className="settings-ui settings-panel-drawer"
        data-settings-dirty={dirty}
        data-settings-busy={busy}
      >
        <header>
          <div>
            <h2 id={id}>{title}</h2>
            <p>{subtitle}</p>
          </div>
          <button
            type="button"
            className="settings-close"
            aria-label={closeLabel}
            disabled={busy}
            onClick={close}
          >
            ×
          </button>
        </header>
        <div className="settings-panel-body">{children}</div>
        {footer ? <footer>{footer}</footer> : null}
      </aside>
    </>,
    document.body,
  );
}
