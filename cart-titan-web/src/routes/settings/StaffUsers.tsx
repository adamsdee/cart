import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, patchJson, postJson } from "../../shared/api/client";
import type { AuthUser } from "../../shared/api/types";

export type Staff = { id: number; email: string; full_name: string; role_codes: string[]; is_active: boolean; access_owner: boolean; access_manager: boolean; zoho_approved: boolean; access_version: number };
type Role = { value: string; label: string; description: string };
type Snapshot = { role_codes?: string[]; is_active?: boolean; access_manager?: boolean; access_owner?: boolean; zoho_approved?: boolean };
type Event = { id: number; actor: string; created_at: string; before: Snapshot; after: Snapshot; action: string };

export function accessSummary(event: Event): string {
  if (event.action === "staff_created") return "Approved staff account for Zoho sign-in.";
  if (event.action === "initial_team_granted") return "Owner granted initial tech-team access management.";
  if (event.action === "owner_initialized") return "Established the approved owner account.";
  if (event.action === "legacy_user_created") return "Created an account using the existing sign-in method.";
  const changes: string[] = [];
  if (event.before.role_codes?.join() !== event.after.role_codes?.join()) changes.push(`Roles: ${event.before.role_codes?.join(", ") || "none"} → ${event.after.role_codes?.join(", ") || "none"}`);
  if (event.before.access_manager !== event.after.access_manager) changes.push(event.after.access_manager ? "Granted access management" : "Removed access management");
  if (!event.before.zoho_approved && event.after.zoho_approved) changes.push("Enabled Zoho sign-in; password sign-in is blocked");
  if (event.before.is_active !== event.after.is_active) changes.push(event.after.is_active ? "Re-enabled account" : "Disabled account and ended its sessions");
  return changes.join(". ") || "Saved access settings.";
}

export function StaffAccessEditor({ actor, staff, roles, saving, error, onSave, onClose }: { actor: AuthUser; staff: Staff; roles: Role[]; saving: boolean; error?: string; onSave: (body: Record<string, unknown>) => void; onClose: () => void }) {
  const [selected, setSelected] = useState(staff.role_codes);
  const [manager, setManager] = useState(staff.access_manager);
  const [active, setActive] = useState(staff.is_active);
  const [zoho, setZoho] = useState(staff.zoho_approved);
  const owner = actor.permissions.includes("staff.owner");
  const blocked = staff.access_owner || String(actor.id) === String(staff.id);
  const canDisable = !blocked && (!staff.access_manager || owner);
  return <section className="dub-card settings-form" aria-label="Edit staff access">
    <h3>{staff.full_name || staff.email}</h3><p>{staff.email}</p>
    {blocked ? <p>{staff.access_owner ? "The owner account is protected." : "Another access manager must change your access."}</p> : null}
    <form onSubmit={e => {
      e.preventDefault();
      const body: Record<string, unknown> = { version: staff.access_version };
      if ([...selected].sort().join() !== [...staff.role_codes].sort().join()) body.role_codes = selected;
      if (owner && manager !== staff.access_manager) body.access_manager = manager;
      if (canDisable && active !== staff.is_active) body.is_active = active;
      if (zoho && !staff.zoho_approved) body.zoho_approved = true;
      if (Object.keys(body).length > 1) onSave(body);
    }}>
      <fieldset disabled={blocked || saving}><legend>Operational roles</legend>
        {roles.filter(r => r.value !== "provider_user").map(r => <label className="settings-check-option" key={r.value}><input type="checkbox" checked={selected.includes(r.value)} onChange={e => setSelected(e.target.checked ? [...selected, r.value] : selected.filter(v => v !== r.value))} />{r.label}<small>{r.description}</small></label>)}
      </fieldset>
      {owner ? <label><input type="checkbox" aria-label="Access manager" checked={manager} disabled={blocked || saving} onChange={e => setManager(e.target.checked)} />Manage staff access in Cart</label> : null}
      <label><input type="checkbox" aria-label="Zoho sign-in" checked={zoho} disabled={blocked || saving || staff.zoho_approved} onChange={e => setZoho(e.target.checked)} />Use Zoho sign-in</label>
      {zoho && !staff.zoho_approved ? <p>This ends password sign-in. Ensure this account is assigned to Cart in Zoho Directory first.</p> : null}
      <label><input type="checkbox" aria-label="Account active" checked={active} disabled={!canDisable || saving} onChange={e => setActive(e.target.checked)} />Account active</label>
      {!active && staff.is_active ? <p>This ends this person’s Cart sessions. Other apps and Zoho must be handled separately.</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      <button className="dub-button dub-button-primary" disabled={blocked || saving} type="submit">{saving ? "Saving…" : "Save access"}</button>
      <button className="dub-button dub-button-outline" type="button" onClick={onClose}>Close</button>
    </form>
  </section>;
}

export function StaffUsers({ actor }: { actor: AuthUser }) {
  const queryClient = useQueryClient();
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);
  const [created, setCreated] = useState<string | null>(null);
  const [form, setForm] = useState({ first_name: "", last_name: "", email: "", role_codes: [] as string[] });
  const users = useQuery({ queryKey: ["staff-users", offset, search], queryFn: () => api<{items: Staff[]; total: number}>(`/settings/users?limit=25&offset=${offset}&search=${encodeURIComponent(search)}`) });
  const meta = useQuery({ queryKey: ["staff-roles"], queryFn: () => api<{role_options: Role[]}>("/settings/users/meta") });
  const history = useQuery({ queryKey: ["staff-history", selectedId], enabled: selectedId !== null, queryFn: () => api<{items: Event[]}>(`/settings/users/${selectedId}/access-history`) });
  const selected = users.data?.items.find(u => u.id === selectedId);
  const refresh = async () => { await queryClient.invalidateQueries({ queryKey: ["staff-users"] }); await queryClient.invalidateQueries({ queryKey: ["staff-history"] }); await queryClient.invalidateQueries({ queryKey: ["settings", "counts"] }); };
  const edit = useMutation({ mutationFn: (body: Record<string, unknown>) => patchJson(`/settings/users/${selectedId}/access`, body), onSuccess: refresh });
  const create = useMutation({ mutationFn: () => postJson("/settings/users/zoho", form), onSuccess: async () => { setCreated(form.email); setAdding(false); setForm({first_name:"",last_name:"",email:"",role_codes:[]}); await refresh(); } });
  return <div className="settings-directory ct-users-shell">
    <h2>Staff access</h2><p>These changes apply to Cart. Staff sign in through their assigned Zoho account.</p>
    <label>Search staff<input value={search} onChange={e => { setSearch(e.target.value); setOffset(0); setSelectedId(null); }} /></label>
    <button className="dub-button dub-button-primary" onClick={() => { setAdding(true); create.reset(); }}>Add staff</button>
    {created ? <p role="status">Prepared {created} for Zoho sign-in. Assign them to Cart in Zoho Directory before they sign in. No password or email was sent.</p> : null}
    {users.isError ? <p role="alert">{users.error.message}</p> : null}
    {meta.isError ? <p role="alert">{meta.error.message}</p> : null}
    {users.isLoading ? <p>Loading staff…</p> : null}
    <div className="dub-table-wrap"><table className="dub-table"><thead><tr><th>Staff</th><th>Roles</th><th>Access management</th><th>Status</th><th>Action</th></tr></thead><tbody>
      {users.data?.items.map(u => <tr key={u.id}><td>{u.full_name}<br />{u.email}</td><td>{u.role_codes.join(", ") || "No operational roles"}</td><td>{u.access_owner ? "Owner" : u.access_manager ? "Access manager" : "None"}</td><td>{u.is_active ? "Active" : "Disabled"}</td><td><button className="dub-button dub-button-outline" onClick={() => { setSelectedId(u.id); edit.reset(); }}>View access</button></td></tr>)}
    </tbody></table></div>
    <p>{users.data?.total || 0} staff accounts</p><button disabled={!offset} onClick={() => { setOffset(Math.max(0, offset-25)); setSelectedId(null); }}>Previous</button><button disabled={offset+25 >= (users.data?.total || 0)} onClick={() => { setOffset(offset+25); setSelectedId(null); }}>Next</button>
    {selected && meta.data ? <>
      <StaffAccessEditor key={`${selected.id}-${selected.access_version}`} actor={actor} staff={selected} roles={meta.data.role_options} saving={edit.isPending} error={edit.error?.message} onSave={body => edit.mutate(body)} onClose={() => setSelectedId(null)} />
      <section className="dub-card"><h3>Access history</h3>{history.isError ? <p role="alert">{history.error.message}</p> : null}{history.data?.items.map(e => <p key={e.id}><strong>{accessSummary(e)}</strong><br />{e.actor} · {new Date(e.created_at).toLocaleString()}</p>)}{history.data?.items.length === 0 ? <p>No recorded access changes.</p> : null}</section>
    </> : null}
    {adding ? <section className="dub-card settings-form"><h3>Add staff for Zoho sign-in</h3><form onSubmit={e => { e.preventDefault(); create.mutate(); }}>
      <label>First name<input required value={form.first_name} onChange={e => setForm({...form,first_name:e.target.value})} /></label><label>Last name<input required value={form.last_name} onChange={e => setForm({...form,last_name:e.target.value})} /></label><label>Company email<input type="email" required value={form.email} onChange={e => setForm({...form,email:e.target.value})} /></label>
      <fieldset disabled={create.isPending}><legend>Operational roles</legend>{meta.data?.role_options.filter(r => r.value !== "provider_user").map(r => <label className="settings-check-option" key={r.value}><input type="checkbox" checked={form.role_codes.includes(r.value)} onChange={e => setForm({...form,role_codes:e.target.checked ? [...form.role_codes,r.value] : form.role_codes.filter(v=>v!==r.value)})} />{r.label}<small>{r.description}</small></label>)}</fieldset>
      {actor.permissions.includes("staff.owner") ? <p>For access management only, leave roles empty, create the account, then grant access management.</p> : null}
      {create.isError ? <p role="alert">{create.error.message}</p> : null}<button className="dub-button dub-button-primary" type="submit" disabled={create.isPending || !meta.data}>Create staff account</button><button type="button" onClick={()=>setAdding(false)}>Cancel</button>
    </form></section> : null}
  </div>;
}
