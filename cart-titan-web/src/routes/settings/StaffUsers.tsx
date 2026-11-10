import { useId, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, patchJson, postJson } from "../../shared/api/client";
import { Notice, PanelHeading, SettingsDrawer } from "./SettingsUI";
import type { AuthUser } from "../../shared/api/types";

export type Staff = {
  id: number;
  email: string;
  full_name: string;
  role_codes: string[];
  is_active: boolean;
  access_owner: boolean;
  access_manager: boolean;
  zoho_approved: boolean;
  access_version: number;
};
type Role = { value: string; label: string; description: string };
type Snapshot = {
  role_codes?: string[];
  is_active?: boolean;
  access_manager?: boolean;
  access_owner?: boolean;
  zoho_approved?: boolean;
};
type Event = {
  id: number;
  actor: string;
  created_at: string;
  before: Snapshot;
  after: Snapshot;
  action: string;
};

export function accessSummary(event: Event): string {
  if (event.action === "staff_created")
    return "Approved staff account for Zoho sign-in.";
  if (event.action === "initial_team_granted")
    return "Owner granted initial tech-team access management.";
  if (event.action === "owner_initialized")
    return "Established the approved owner account.";
  if (event.action === "legacy_user_created")
    return "Created an account using the existing sign-in method.";
  const changes: string[] = [];
  if (event.before.role_codes?.join() !== event.after.role_codes?.join())
    changes.push(
      `Roles: ${event.before.role_codes?.join(", ") || "none"} → ${event.after.role_codes?.join(", ") || "none"}`,
    );
  if (event.before.access_manager !== event.after.access_manager)
    changes.push(
      event.after.access_manager
        ? "Granted access management"
        : "Removed access management",
    );
  if (!event.before.zoho_approved && event.after.zoho_approved)
    changes.push("Enabled Zoho sign-in; password sign-in is blocked");
  if (event.before.is_active !== event.after.is_active)
    changes.push(
      event.after.is_active
        ? "Re-enabled account"
        : "Disabled account and ended its sessions",
    );
  return changes.join(". ") || "Saved access settings.";
}

export function StaffAccessEditor({
  actor,
  staff,
  roles,
  saving,
  error,
  onSave,
  onClose,
  history,
}: {
  actor: AuthUser;
  staff: Staff;
  roles: Role[];
  saving: boolean;
  error?: string;
  onSave: (body: Record<string, unknown>) => void;
  onClose: () => void;
  history?: ReactNode;
}) {
  const id = useId();
  const [selected, setSelected] = useState(staff.role_codes);
  const [manager, setManager] = useState(staff.access_manager);
  const [active, setActive] = useState(staff.is_active);
  const [zoho, setZoho] = useState(staff.zoho_approved);
  const owner = actor.permissions.includes("staff.owner");
  const blocked = staff.access_owner || String(actor.id) === String(staff.id);
  const canDisable = !blocked && (!staff.access_manager || owner);
  const dirty =
    selected.slice().sort().join() !== staff.role_codes.slice().sort().join() ||
    manager !== staff.access_manager ||
    active !== staff.is_active ||
    zoho !== staff.zoho_approved;
  return (
    <SettingsDrawer
      title="Edit staff access"
      subtitle="Cart access is separate from access to other apps."
      onClose={onClose}
      dirty={dirty}
      busy={saving}
      footer={
        <>
          <span className="settings-footer-note">
            Access changes apply to Cart.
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
            Close
          </button>
          <button
            className="settings-action primary"
            form={id}
            disabled={blocked || saving}
            type="submit"
          >
            {saving ? "Saving…" : "Save access"}
          </button>
        </>
      }
    >
      <form
        id={id}
        className="settings-stack"
        onSubmit={(e) => {
          e.preventDefault();
          if (blocked || saving) return;
          const body: Record<string, unknown> = {
            version: staff.access_version,
          };
          if (
            [...selected].sort().join() !== [...staff.role_codes].sort().join()
          )
            body.role_codes = selected;
          if (owner && manager !== staff.access_manager)
            body.access_manager = manager;
          if (canDisable && active !== staff.is_active) body.is_active = active;
          if (zoho && !staff.zoho_approved) body.zoho_approved = true;
          if (Object.keys(body).length > 1) onSave(body);
        }}
      >
        <Notice title={staff.full_name || staff.email}>{staff.email}</Notice>
        {blocked ? (
          <Notice warning title="Protected account">
            {staff.access_owner
              ? "The owner account is protected."
              : "Another access manager must change your access."}
          </Notice>
        ) : null}
        <fieldset disabled={blocked || saving}>
          <legend>Operational roles</legend>
          <p>Choose the roles needed for this person's work.</p>
          {roles
            .filter((r) => r.value !== "provider_user")
            .map((r) => (
              <label className="settings-check-option" key={r.value}>
                <input
                  type="checkbox"
                  checked={selected.includes(r.value)}
                  onChange={(e) =>
                    setSelected(
                      e.target.checked
                        ? [...selected, r.value]
                        : selected.filter((v) => v !== r.value),
                    )
                  }
                />
                {r.label}
                <small>{r.description}</small>
              </label>
            ))}
        </fieldset>
        {owner ? (
          <label className="settings-check-option">
            <input
              type="checkbox"
              aria-label="Access manager"
              checked={manager}
              disabled={blocked || saving}
              onChange={(e) => setManager(e.target.checked)}
            />
            Manage staff access in Cart
            <small>Owner-controlled permission, separate from job roles.</small>
          </label>
        ) : null}
        <label className="settings-check-option">
          <input
            type="checkbox"
            aria-label="Zoho sign-in"
            checked={zoho}
            disabled={blocked || saving || staff.zoho_approved}
            onChange={(e) => setZoho(e.target.checked)}
          />
          Use Zoho sign-in
          <small>The account must be assigned to Cart in Zoho Directory.</small>
        </label>
        {zoho && !staff.zoho_approved ? (
          <Notice warning title="Changes the sign-in method">
            This ends password sign-in. Ensure this account is assigned to Cart
            in Zoho Directory first.
          </Notice>
        ) : null}
        <label className="settings-check-option">
          <input
            type="checkbox"
            aria-label="Account active"
            checked={active}
            disabled={!canDisable || saving}
            onChange={(e) => setActive(e.target.checked)}
          />
          Account active
          <small>
            Turning this off ends Cart sessions. Zoho and other apps are
            separate.
          </small>
        </label>
        {!active && staff.is_active ? (
          <Notice warning title="Ends Cart sessions">
            This ends this person’s Cart sessions. Other apps and Zoho must be
            handled separately.
          </Notice>
        ) : null}
        {error ? (
          <div className="settings-error" role="alert">
            {error}
          </div>
        ) : null}
      </form>
      {history ? (
        <details className="settings-history">
          <summary>Access history</summary>
          {history}
        </details>
      ) : null}
    </SettingsDrawer>
  );
}

export function StaffUsers({ actor }: { actor: AuthUser }) {
  const id = useId();
  const queryClient = useQueryClient();
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);
  const [created, setCreated] = useState<string | null>(null);
  const [form, setForm] = useState({
    first_name: "",
    last_name: "",
    email: "",
    role_codes: [] as string[],
  });
  const users = useQuery({
    queryKey: ["staff-users", offset, search],
    queryFn: () =>
      api<{ items: Staff[]; total: number }>(
        `/settings/users?limit=25&offset=${offset}&search=${encodeURIComponent(search)}`,
      ),
  });
  const meta = useQuery({
    queryKey: ["staff-roles"],
    queryFn: () => api<{ role_options: Role[] }>("/settings/users/meta"),
  });
  const history = useQuery({
    queryKey: ["staff-history", selectedId],
    enabled: selectedId !== null,
    queryFn: () =>
      api<{ items: Event[] }>(`/settings/users/${selectedId}/access-history`),
  });
  const selected = users.data?.items.find((u) => u.id === selectedId);
  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["staff-users"] });
    await queryClient.invalidateQueries({ queryKey: ["staff-history"] });
    await queryClient.invalidateQueries({ queryKey: ["settings", "counts"] });
  };
  const edit = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      patchJson(`/settings/users/${selectedId}/access`, body),
    onSuccess: async () => {
      setSelectedId(null);
      await refresh();
    },
  });
  const create = useMutation({
    mutationFn: () => postJson("/settings/users/zoho", form),
    onSuccess: async () => {
      setCreated(form.email);
      setAdding(false);
      setForm({ first_name: "", last_name: "", email: "", role_codes: [] });
      await refresh();
    },
  });
  const dirty = !!(
    form.first_name ||
    form.last_name ||
    form.email ||
    form.role_codes.length
  );
  const cancel = () => {
    if (
      !create.isPending &&
      (!dirty || window.confirm("Discard your unsaved Settings changes?"))
    ) {
      setAdding(false);
      setForm({ first_name: "", last_name: "", email: "", role_codes: [] });
    }
  };
  return (
    <div className="settings-ui settings-stack">
      <PanelHeading
        title="Staff access"
        copy="Choose job roles separately from access management. Staff use their assigned Zoho account."
        action={
          <button
            className="settings-action primary"
            onClick={() => {
              setAdding(true);
              create.reset();
            }}
          >
            Add staff
          </button>
        }
      />
      <label>
        Search staff
        <input
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setOffset(0);
            setSelectedId(null);
          }}
        />
      </label>
      {created ? (
        <Notice title="Staff account prepared">
          <span role="status">
            Prepared {created} for Zoho sign-in. Assign them to Cart in Zoho
            Directory before they sign in. No password or email was sent.
          </span>
        </Notice>
      ) : null}
      {users.isError ? (
        <div className="settings-error" role="alert">
          {users.error.message}
        </div>
      ) : null}
      {meta.isError ? (
        <div className="settings-error" role="alert">
          {meta.error.message}
        </div>
      ) : null}
      {users.isLoading ? <p>Loading staff…</p> : null}
      <div className="settings-table-surface">
        <table>
          <thead>
            <tr>
              <th>Staff</th>
              <th>Roles</th>
              <th>Access management</th>
              <th>Status</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {users.data?.items.map((u) => (
              <tr key={u.id}>
                <td>
                  <strong>{u.full_name}</strong>
                  <span>{u.email}</span>
                </td>
                <td>
                  {u.role_codes
                    .map(
                      (code) =>
                        meta.data?.role_options.find((r) => r.value === code)
                          ?.label || code.replaceAll("_", " "),
                    )
                    .join(", ") || "No operational roles"}
                </td>
                <td>
                  {u.access_owner
                    ? "Owner"
                    : u.access_manager
                      ? "Access manager"
                      : "None"}
                </td>
                <td>
                  <span
                    className={`settings-status ${u.is_active ? "ready" : ""}`}
                  >
                    {u.is_active ? "Active" : "Disabled"}
                  </span>
                </td>
                <td>
                  <button
                    className="settings-link"
                    onClick={() => {
                      setSelectedId(u.id);
                      edit.reset();
                    }}
                  >
                    View access →
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="settings-form-actions">
        <span className="settings-count">
          {users.data?.total || 0} staff accounts · showing{" "}
          {offset + (users.data?.items.length ? 1 : 0)}–
          {offset + (users.data?.items.length || 0)}
        </span>
        <button
          className="settings-action"
          disabled={!offset}
          onClick={() => {
            setOffset(Math.max(0, offset - 25));
            setSelectedId(null);
          }}
        >
          Previous
        </button>
        <button
          className="settings-action"
          disabled={offset + 25 >= (users.data?.total || 0)}
          onClick={() => {
            setOffset(offset + 25);
            setSelectedId(null);
          }}
        >
          Next
        </button>
      </div>
      {selected && meta.data ? (
        <StaffAccessEditor
          key={`${selected.id}-${selected.access_version}`}
          actor={actor}
          staff={selected}
          roles={meta.data.role_options}
          saving={edit.isPending}
          error={edit.error?.message}
          onSave={(body) => edit.mutate(body)}
          onClose={() => setSelectedId(null)}
          history={
            <div className="settings-stack">
              {history.isLoading ? <p>Loading access history…</p> : null}
              {history.isError ? (
                <p role="alert">{history.error.message}</p>
              ) : null}
              {history.data?.items.map((e) => (
                <div className="settings-history-entry" key={e.id}>
                  <strong>{accessSummary(e)}</strong>
                  <p>
                    {e.actor} · {new Date(e.created_at).toLocaleString()}
                  </p>
                </div>
              ))}
              {history.data?.items.length === 0 ? (
                <p>No recorded access changes.</p>
              ) : null}
            </div>
          }
        />
      ) : null}
      {adding ? (
        <SettingsDrawer
          title="Add staff for Zoho sign-in"
          subtitle="Set up their identity and the roles needed for their work."
          onClose={() => {
            setAdding(false);
            setForm({
              first_name: "",
              last_name: "",
              email: "",
              role_codes: [],
            });
          }}
          dirty={dirty}
          busy={create.isPending}
          footer={
            <>
              <span className="settings-footer-note">
                Cart must also be assigned in Zoho.
              </span>
              <button
                className="settings-action"
                type="button"
                disabled={create.isPending}
                onClick={cancel}
              >
                Cancel
              </button>
              <button
                className="settings-action primary"
                form={id}
                type="submit"
                disabled={create.isPending || !meta.data}
              >
                Create staff account
              </button>
            </>
          }
        >
          <form
            id={id}
            className="settings-stack"
            onSubmit={(e) => {
              e.preventDefault();
              if (!create.isPending && meta.data) create.mutate();
            }}
          >
            <fieldset className="settings-stack" disabled={create.isPending}>
              <div className="settings-grid">
                <label>
                  First name
                  <input
                    required
                    value={form.first_name}
                    onChange={(e) =>
                      setForm({ ...form, first_name: e.target.value })
                    }
                  />
                </label>
                <label>
                  Last name
                  <input
                    required
                    value={form.last_name}
                    onChange={(e) =>
                      setForm({ ...form, last_name: e.target.value })
                    }
                  />
                </label>
              </div>
              <label>
                Company email
                <input
                  type="email"
                  required
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                />
              </label>
              <fieldset>
                <legend>Operational roles</legend>
                {meta.data?.role_options
                  .filter((r) => r.value !== "provider_user")
                  .map((r) => (
                    <label className="settings-check-option" key={r.value}>
                      <input
                        type="checkbox"
                        checked={form.role_codes.includes(r.value)}
                        onChange={(e) =>
                          setForm({
                            ...form,
                            role_codes: e.target.checked
                              ? [...form.role_codes, r.value]
                              : form.role_codes.filter((v) => v !== r.value),
                          })
                        }
                      />
                      {r.label}
                      <small>{r.description}</small>
                    </label>
                  ))}
              </fieldset>
            </fieldset>
            <Notice title="Zoho sign-in">
              Assign this person to Cart in Zoho Directory before they sign in.
              Creating this account sends no password or email.
            </Notice>
            {actor.permissions.includes("staff.owner") ? (
              <p>
                For access management only, leave roles empty, create the
                account, then grant access management.
              </p>
            ) : null}
            {create.isError ? (
              <div className="settings-error" role="alert">
                {create.error.message}
              </div>
            ) : null}
          </form>
        </SettingsDrawer>
      ) : null}
    </div>
  );
}
