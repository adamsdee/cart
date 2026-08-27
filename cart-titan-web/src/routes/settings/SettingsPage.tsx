import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { api, patchJson, postJson } from "../../shared/api/client";
import type { ListResponse } from "../../shared/api/types";
import { titleCase } from "../../shared/formatting/format";
import { hasPermission, isHeadOps } from "../../app/access";
import { useAuth } from "../../shared/auth/AuthContext";
import { PageHeader } from "../../shared/ui/PageHeader";
import { DataTable } from "../../shared/ui/DataTable";
import { BlockedState, ErrorState, LoadingState } from "../../shared/ui/StateViews";

type SettingsSection = "providers" | "coverage" | "deliveryRules" | "fallbackRules" | "sameDayPolicies" | "users" | "integrations";

const sections: Record<SettingsSection, { label: string; list: string; meta: string; detail: (id: string) => string; create?: string; update: (id: string) => string }> = {
  providers: { label: "Delivery partners", list: "/settings/providers", meta: "/settings/providers/meta", detail: (id) => `/settings/providers/${id}`, create: "/settings/providers", update: (id) => `/settings/providers/${id}` },
  coverage: { label: "Coverage", list: "/settings/coverage", meta: "/settings/coverage/meta", detail: () => "/settings/coverage", update: () => "/settings/coverage" },
  deliveryRules: { label: "Delivery pricing", list: "/settings/delivery-rules", meta: "/settings/delivery-rules/meta", detail: (id) => `/settings/delivery-rules/${id}`, update: (id) => `/settings/delivery-rules/${id}` },
  fallbackRules: { label: "Fallback rules", list: "/settings/fallback-rules", meta: "/settings/fallback-rules/meta", detail: (id) => `/settings/fallback-rules/${id}`, create: "/settings/fallback-rules", update: (id) => `/settings/fallback-rules/${id}` },
  sameDayPolicies: { label: "Same-day policy", list: "/settings/same-day-policies", meta: "/settings/same-day-policies/meta", detail: (id) => `/settings/same-day-policies/${id}`, update: (id) => `/settings/same-day-policies/${id}` },
  users: { label: "Users", list: "/settings/users", meta: "/settings/users/meta", detail: () => "/settings/users", create: "/settings/users", update: () => "/settings/users" },
  integrations: { label: "Integrations", list: "/settings/integrations", meta: "/settings/integrations/meta", detail: (id) => `/settings/integrations/${id}`, create: "/settings/integrations", update: (id) => `/settings/integrations/${id}` },
};

const rowId = (row: Record<string, unknown>) => String(row.id || row.user_id || row.provider_code || row.code || row.rule_id || row.integration_id || row.email || "");

const sectionAccess: Record<SettingsSection, string[]> = {
  providers: ["admin.settings", "settings.providers.read"],
  coverage: ["admin.settings", "settings.coverage.read"],
  deliveryRules: ["admin.settings", "settings.delivery_rules.read"],
  fallbackRules: ["admin.settings", "settings.fallback_rules.read"],
  sameDayPolicies: ["admin.settings", "settings.same_day_policies.read"],
  users: ["admin.settings", "settings.users.read"],
  integrations: ["admin.settings", "settings.integrations.read"],
};

type Option = { value: string; label: string };

const optionLabel = (option: Option | string | Record<string, unknown>) => {
  if (typeof option === "string") return { value: option, label: titleCase(option) };
  const record = option as Record<string, unknown>;
  return { value: String(record.value || record.code || record.role_code || record.state_code || ""), label: String(record.label || record.name || record.role_name || record.state_name || record.value || record.code || "") };
};

const boolLabel = (value: unknown) => (value ? "Yes" : "No");

export const SettingsPage = () => {
  const { user } = useAuth();
  const [section, setSection] = useState<SettingsSection>("providers");
  const [search, setSearch] = useState("");
  const [activeId, setActiveId] = useState<string | null>(null);
  const [geographyPayload, setGeographyPayload] = useState("");
  const [userForm, setUserForm] = useState({ first_name: "", last_name: "", email: "", role_codes: [] as string[], send_welcome_email: true, is_active: true });
  const [passwordDraft, setPasswordDraft] = useState<{ draft_token: string; temporary_password: string } | null>(null);
  const [lastCreatedUser, setLastCreatedUser] = useState<Record<string, unknown> | null>(null);
  const config = sections[section];
  const queryClient = useQueryClient();
  const canAccessSection = (key: SettingsSection) => isHeadOps(user) || sectionAccess[key].some((permission) => hasPermission(user, permission));
  const visibleSections = (Object.keys(sections) as SettingsSection[]).filter(canAccessSection);
  const effectiveSection = canAccessSection(section) ? section : visibleSections[0];
  const effectiveConfig = effectiveSection ? sections[effectiveSection] : config;
  const listQuery = useQuery({ queryKey: ["settings", section, "list"], queryFn: () => api<ListResponse>(config.list) });
  const metaQuery = useQuery({ queryKey: ["settings", section, "meta"], queryFn: () => api<Record<string, unknown>>(config.meta) });
  const detailQuery = useQuery({ queryKey: ["settings", section, activeId], enabled: Boolean(activeId), queryFn: () => api<Record<string, unknown>>(config.detail(activeId || "")) });
  const actionMutation = useMutation({
    mutationFn: ({ action, id, payload }: { action: "save" | "submit" | "approve" | "reject" | "create"; id?: string; payload?: unknown }) => {
      if (action === "create" && config.create) return postJson(config.create, payload);
      if (action === "save" && id) return patchJson(config.update(id), payload);
      if (action === "reject" && id) return postJson(`${config.detail(id)}/reject`, payload || { reason: "Rejected from Cart Titan settings" });
      if (action !== "save" && id) return postJson(`${config.detail(id)}/${action}`);
      throw new Error("Unsupported settings action");
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings", section] });
    },
  });
  const uploadMutation = useMutation({
    mutationFn: ({ providerCode, formData }: { providerCode: string; formData: FormData }) =>
      api(`/settings/providers/${providerCode}/contracts/upload`, {
        method: "POST",
        body: formData,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings", section] });
    },
  });
  const removeContractMutation = useMutation({
    mutationFn: ({ providerCode, contractId }: { providerCode: string; contractId: string }) =>
      api(`/settings/providers/${providerCode}/contracts/${contractId}`, { method: "DELETE" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings", "providers"] });
    },
  });
  const coverageMutation = useMutation({
    mutationFn: (payload: unknown) => patchJson("/settings/coverage", payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings", "coverage"] });
    },
  });
  const bootstrapStatesMutation = useMutation({
    mutationFn: () => postJson("/settings/coverage/reference-states/bootstrap"),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings", "coverage"] });
    },
  });
  const importGeographyMutation = useMutation({
    mutationFn: (payload: unknown) => postJson("/settings/coverage/reference-geography/import", payload),
    onSuccess: async () => {
      setGeographyPayload("");
      await queryClient.invalidateQueries({ queryKey: ["settings", "coverage"] });
    },
  });
  const passwordDraftMutation = useMutation({
    mutationFn: () => postJson<{ draft_token: string; temporary_password: string }>("/settings/users/password-draft", {
      first_name: userForm.first_name,
      last_name: userForm.last_name,
      email: userForm.email,
      role_codes: userForm.role_codes,
    }),
    onSuccess: setPasswordDraft,
  });
  const createUserMutation = useMutation({
    mutationFn: () => postJson<Record<string, unknown>>("/settings/users", {
      ...userForm,
      password_draft_token: passwordDraft?.draft_token,
      generate_password: !passwordDraft?.draft_token,
    }),
    onSuccess: async (createdUser) => {
      setLastCreatedUser(createdUser);
      setPasswordDraft(null);
      setUserForm({ first_name: "", last_name: "", email: "", role_codes: [], send_welcome_email: true, is_active: true });
      await queryClient.invalidateQueries({ queryKey: ["settings", "users"] });
    },
  });

  const rows = useMemo<Array<Record<string, unknown> & { id: string }>>(() => {
    const rawRows = (listQuery.data?.items || []) as Record<string, unknown>[];
    const needle = search.trim().toLowerCase();
    const filteredRows = needle ? rawRows.filter((row) => JSON.stringify(row).toLowerCase().includes(needle)) : rawRows;
    return filteredRows.map((row, index) => ({ id: rowId(row) || String(index), ...row }));
  }, [listQuery.data, search]);

  useEffect(() => {
    if (effectiveSection !== section) setSection(effectiveSection);
  }, [effectiveSection, section]);

  if (!effectiveSection) {
    return <BlockedState title="Restricted settings" copy="No settings sections are available for your current role." />;
  }

  if (effectiveSection !== section) {
    return <LoadingState label="Loading settings section" />;
  }

  return (
    <div className={`route-stack ${activeId ? "has-route-drawer" : ""}`} data-route="settings">
      <PageHeader kicker="Settings" title={effectiveConfig.label} copy="Staff-managed operational settings with route-owned lists, details, and approval actions." />
      <section className="queue-layout settings-layout">
        <aside className="queue-rail">
          {visibleSections.map((key) => (
            <button key={key} className={`queue-pill ${section === key ? "active" : ""}`} type="button" onClick={() => { setSection(key); setActiveId(null); }}>
              <span>{sections[key].label}</span>
            </button>
          ))}
        </aside>
        <section className="settings-directory">
          <form className="settings-search" onSubmit={(event) => event.preventDefault()}>
            <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder={`Search ${config.label.toLowerCase()}`} />
            {config.create ? <button className="dub-button dub-button-outline" type="button" onClick={() => setActiveId("__new__")}>New</button> : null}
          </form>
          {listQuery.isLoading ? <LoadingState label={`Loading ${config.label}`} /> : null}
          {listQuery.isError ? <ErrorState message={listQuery.error.message} onRetry={() => void listQuery.refetch()} /> : null}
          {listQuery.data && section === "coverage" ? (
            <CoverageDirectory
              rows={rows}
              summary={(listQuery.data as Record<string, unknown>).summary as Record<string, unknown> | undefined}
              meta={metaQuery.data}
              saving={coverageMutation.isPending || bootstrapStatesMutation.isPending || importGeographyMutation.isPending}
              geographyPayload={geographyPayload}
              onGeographyPayloadChange={setGeographyPayload}
              onBootstrapStates={() => bootstrapStatesMutation.mutate()}
              onImportGeography={() => importGeographyMutation.mutate(JSON.parse(geographyPayload || "{}"))}
              onToggle={(row, field) =>
                coverageMutation.mutate({
                  store_code: row.store_code,
                  delivery_area_code: row.delivery_area_code,
                  reference_lga_code: row.reference_lga_code,
                  [field]: !row[field],
                })
              }
              onSaveMapping={(payload) => coverageMutation.mutate(payload)}
            />
          ) : null}
          {listQuery.data && section === "users" ? (
            <UsersDirectory
              rows={rows}
              meta={metaQuery.data}
              userForm={userForm}
              passwordDraft={passwordDraft}
              lastCreatedUser={lastCreatedUser}
              saving={passwordDraftMutation.isPending || createUserMutation.isPending}
              onUserFormChange={(nextForm) => {
                setUserForm(nextForm);
                setPasswordDraft(null);
              }}
              onGeneratePassword={() => passwordDraftMutation.mutate()}
              onCreateUser={() => createUserMutation.mutate()}
            />
          ) : null}
          {listQuery.data && section !== "coverage" && section !== "users" ? (
            <DataTable
              rows={rows}
              columns={[
                { key: "name", header: "Record", render: (row) => <div><strong>{String(row.name || row.label || row.title || row.provider_name || row.provider_code || row.id)}</strong><p className="row-subtitle">{String(row.status || row.approval_status || row.code || "")}</p></div> },
                { key: "scope", header: "Scope", render: (row) => String(row.store_code || row.channel_code || row.state_code || row.provider_code || "-") },
                { key: "state", header: "State", render: (row) => <span className="status-chip">{titleCase(row.approval_status || row.status || row.is_active)}</span> },
              ]}
              emptyTitle={`No ${config.label.toLowerCase()} records`}
              onRowClick={(row) => setActiveId(rowId(row))}
            />
          ) : null}
        </section>
      </section>
      {activeId ? (
        <SettingsDetail
          title={activeId === "__new__" ? `New ${config.label}` : config.label}
          detail={activeId === "__new__" ? {} : detailQuery.data}
          loading={detailQuery.isLoading}
          error={detailQuery.error?.message}
          canCreate={Boolean(config.create)}
          saving={actionMutation.isPending}
          onClose={() => setActiveId(null)}
          onSave={(payload) => actionMutation.mutate({ action: activeId === "__new__" ? "create" : "save", id: activeId, payload })}
          onSubmit={() => activeId && actionMutation.mutate({ action: "submit", id: activeId })}
          onApprove={() => activeId && actionMutation.mutate({ action: "approve", id: activeId })}
          onReject={() => activeId && actionMutation.mutate({ action: "reject", id: activeId })}
          onUpload={
            section === "providers" && activeId && activeId !== "__new__"
              ? (formData) => uploadMutation.mutate({ providerCode: activeId, formData })
              : undefined
          }
          onRemoveContract={
            section === "providers" && activeId && activeId !== "__new__"
              ? (contractId) => removeContractMutation.mutate({ providerCode: activeId, contractId })
              : undefined
          }
        />
      ) : null}
    </div>
  );
};

const CoverageDirectory = ({
  rows,
  summary,
  meta,
  saving,
  geographyPayload,
  onGeographyPayloadChange,
  onBootstrapStates,
  onImportGeography,
  onToggle,
  onSaveMapping,
}: {
  rows: Array<Record<string, unknown> & { id: string }>;
  summary?: Record<string, unknown>;
  meta?: Record<string, unknown>;
  saving: boolean;
  geographyPayload: string;
  onGeographyPayloadChange: (value: string) => void;
  onBootstrapStates: () => void;
  onImportGeography: () => void;
  onToggle: (row: Record<string, unknown>, field: "visible" | "serviceable") => void;
  onSaveMapping: (payload: unknown) => void;
}) => {
  const areaOptions = ((meta?.delivery_area_options as Array<Record<string, unknown>> | undefined) || []);

  return (
    <div className="settings-directory">
      <div className="settings-pills">
        <span className="status-chip">{Number(summary?.delivery_area_count || 0)} delivery areas</span>
        <span className="status-chip">{Number(summary?.coverage_row_count || 0)} coverage rows</span>
        <span className="status-chip">{Number(summary?.reference_lga_count || 0)} LGAs</span>
      </div>
      <div className="action-row">
        <button className="dub-button dub-button-outline" type="button" disabled={saving} onClick={onBootstrapStates}>Bootstrap states</button>
      </div>
      <form className="settings-form" onSubmit={(event) => {
        event.preventDefault();
        onImportGeography();
      }}>
        <label className="settings-form-span">Reference geography JSON<textarea rows={4} value={geographyPayload} onChange={(event) => onGeographyPayloadChange(event.target.value)} placeholder='{"states": [], "lgas": []}' /></label>
        <button className="dub-button dub-button-outline" type="submit" disabled={saving || !geographyPayload.trim()}>Import geography</button>
      </form>
      <form className="settings-form" onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        onSaveMapping({
          store_code: String(form.get("store_code") || ""),
          reference_lga_code: String(form.get("reference_lga_code") || "") || null,
          delivery_area_code: String(form.get("delivery_area_code") || ""),
          visible: form.get("visible") === "on",
          serviceable: form.get("serviceable") === "on",
          source_note: String(form.get("source_note") || "") || null,
        });
        event.currentTarget.reset();
      }}>
        <div className="settings-form-grid">
          <label>Store<input name="store_code" placeholder="trr / uby / woocommerce" required /></label>
          <label>Reference LGA<input name="reference_lga_code" placeholder="LA-IKEJA" /></label>
          <label>Delivery area<select name="delivery_area_code" required>
            <option value="">Select delivery area</option>
            {areaOptions.map((option) => (
              <option key={`${option.store_code}:${option.delivery_area_code}`} value={String(option.delivery_area_code || "")}>
                {String(option.store_code || "").toUpperCase()} · {String(option.delivery_area_label || option.delivery_area_code || "")}
              </option>
            ))}
          </select></label>
          <label className="settings-checkbox-row"><input name="visible" type="checkbox" defaultChecked /> Visible</label>
          <label className="settings-checkbox-row"><input name="serviceable" type="checkbox" defaultChecked /> Serviceable</label>
          <label className="settings-form-span">Source note<textarea name="source_note" rows={3} /></label>
        </div>
        <button className="dub-button dub-button-outline" type="submit" disabled={saving}>Save coverage mapping</button>
      </form>
      <DataTable
        rows={rows}
        columns={[
          { key: "lga", header: "LGA", render: (row) => <div><strong>{String(row.reference_lga_name || row.delivery_area_label || "-")}</strong><p className="row-subtitle">{String(row.reference_lga_code || row.delivery_area_code || "")}</p></div> },
          { key: "state", header: "State", render: (row) => String(row.state_name || row.state_code || "-") },
          { key: "area", header: "Delivery area", render: (row) => String(row.delivery_area_label || row.delivery_area_code || "-") },
          { key: "visible", header: "Visible", render: (row) => <button className="queue-pill compact-btn" type="button" disabled={saving} onClick={() => onToggle(row, "visible")}>{boolLabel(row.visible)}</button> },
          { key: "serviceable", header: "Serviceable", render: (row) => <button className="queue-pill compact-btn" type="button" disabled={saving} onClick={() => onToggle(row, "serviceable")}>{boolLabel(row.serviceable)}</button> },
          { key: "posture", header: "Price posture", render: (row) => titleCase(row.resolution_posture) },
          { key: "zone", header: "Zone", render: (row) => titleCase(row.geopolitical_zone_code) },
        ]}
        emptyTitle="No coverage records"
      />
    </div>
  );
};

const UsersDirectory = ({
  rows,
  meta,
  userForm,
  passwordDraft,
  lastCreatedUser,
  saving,
  onUserFormChange,
  onGeneratePassword,
  onCreateUser,
}: {
  rows: Array<Record<string, unknown> & { id: string }>;
  meta?: Record<string, unknown>;
  userForm: { first_name: string; last_name: string; email: string; role_codes: string[]; send_welcome_email: boolean; is_active: boolean };
  passwordDraft: { draft_token: string; temporary_password: string } | null;
  lastCreatedUser: Record<string, unknown> | null;
  saving: boolean;
  onUserFormChange: (value: { first_name: string; last_name: string; email: string; role_codes: string[]; send_welcome_email: boolean; is_active: boolean }) => void;
  onGeneratePassword: () => void;
  onCreateUser: () => void;
}) => {
  const roleOptions = ((meta?.role_options as Array<Option | string | Record<string, unknown>> | undefined) || []).map(optionLabel);
  const canGenerate = Boolean(userForm.first_name.trim() && userForm.last_name.trim() && userForm.email.trim() && userForm.role_codes.length);
  const updateRoles = (roleCode: string, checked: boolean) => {
    const nextRoles = checked ? [...new Set([...userForm.role_codes, roleCode])] : userForm.role_codes.filter((code) => code !== roleCode);
    onUserFormChange({ ...userForm, role_codes: nextRoles });
  };

  return (
    <div className="settings-directory">
      {lastCreatedUser ? (
        <section className="settings-provider-summary">
          <h3>Last created user</h3>
          <div className="detail-grid">
            <div><dt>Email</dt><dd>{String(lastCreatedUser.email || "-")}</dd></div>
            <div><dt>Status</dt><dd>{titleCase(lastCreatedUser.status)}</dd></div>
            <div><dt>Temporary password</dt><dd>{String(lastCreatedUser.temporary_password || "Sent by email")}</dd></div>
          </div>
        </section>
      ) : null}
      <form className="settings-form" onSubmit={(event) => {
        event.preventDefault();
        onCreateUser();
      }}>
        <div className="settings-form-grid">
          <label>First name<input value={userForm.first_name} onChange={(event) => onUserFormChange({ ...userForm, first_name: event.target.value })} required /></label>
          <label>Last name<input value={userForm.last_name} onChange={(event) => onUserFormChange({ ...userForm, last_name: event.target.value })} required /></label>
          <label className="settings-form-span">Email<input type="email" value={userForm.email} onChange={(event) => onUserFormChange({ ...userForm, email: event.target.value })} required /></label>
          <div className="settings-form-span settings-check-group-shell">
            <span className="settings-provider-label">Roles</span>
            <div className="settings-check-group">
              {roleOptions.map((option) => (
                <label className="settings-check-option" key={option.value}>
                  <input type="checkbox" checked={userForm.role_codes.includes(option.value)} onChange={(event) => updateRoles(option.value, event.target.checked)} />
                  <span>{option.label}</span>
                </label>
              ))}
            </div>
          </div>
          <label className="settings-checkbox-row"><input type="checkbox" checked={userForm.send_welcome_email} onChange={(event) => onUserFormChange({ ...userForm, send_welcome_email: event.target.checked })} /> Send invite email</label>
          <label className="settings-checkbox-row"><input type="checkbox" checked={userForm.is_active} onChange={(event) => onUserFormChange({ ...userForm, is_active: event.target.checked })} /> Active</label>
        </div>
        {passwordDraft ? (
          <div className="settings-provider-field">
            <span className="settings-provider-label">Generated password</span>
            <strong>{passwordDraft.temporary_password}</strong>
          </div>
        ) : null}
        <div className="settings-form-actions">
          <button className="dub-button dub-button-outline" type="button" disabled={saving || !canGenerate} onClick={onGeneratePassword}>Generate password</button>
          <button className="dub-button dub-button-primary" type="submit" disabled={saving || !passwordDraft}>Create user and send invite</button>
        </div>
      </form>
      <DataTable
        rows={rows}
        columns={[
          { key: "user", header: "User", render: (row) => <div><strong>{String(row.name || `${row.first_name || ""} ${row.last_name || ""}`.trim() || row.email)}</strong><p className="row-subtitle">{String(row.email || "")}</p></div> },
          { key: "roles", header: "Roles", render: (row) => Array.isArray(row.role_codes) ? row.role_codes.map(String).join(" · ") : "-" },
          { key: "status", header: "Status", render: (row) => <span className="status-chip">{titleCase(row.status || (row.is_active ? "active" : "inactive"))}</span> },
        ]}
        emptyTitle="No users"
      />
    </div>
  );
};

const SettingsDetail = ({
  title,
  detail,
  loading,
  error,
  canCreate,
  saving,
  onClose,
  onSave,
  onSubmit,
  onApprove,
  onReject,
  onUpload,
  onRemoveContract,
}: {
  title: string;
  detail?: Record<string, unknown>;
  loading: boolean;
  error?: string;
  canCreate: boolean;
  saving: boolean;
  onClose: () => void;
  onSave: (payload: unknown) => void;
  onSubmit: () => void;
  onApprove: () => void;
  onReject: () => void;
  onUpload?: (formData: FormData) => void;
  onRemoveContract?: (contractId: string) => void;
}) => {
  const [raw, setRaw] = useState("{}");
  const rawValue = detail ? JSON.stringify(detail, null, 2) : raw;

  return (
    <aside className="drawer settings-drawer">
      <div className="dub-card-head">
        <div>
          <p className="dub-card-label">Settings detail</p>
          <h2 className="dub-heading-sm">{title}</h2>
        </div>
        <button className="icon-btn" type="button" onClick={onClose} aria-label="Close settings detail">x</button>
      </div>
      {loading ? <LoadingState label="Loading detail" /> : null}
      {error ? <p className="form-error">{error}</p> : null}
      <form className="settings-form" onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const payload = String(form.get("payload") || "{}");
        onSave(JSON.parse(payload));
      }}>
        <label className="settings-form-span">Payload JSON<textarea name="payload" rows={18} value={rawValue} onChange={(event) => setRaw(event.target.value)} /></label>
        <div className="settings-form-actions">
          <button className="dub-button dub-button-primary" type="submit" disabled={saving || (!detail && !canCreate)}>Save</button>
          {detail ? <button className="dub-button dub-button-outline" type="button" disabled={saving} onClick={onSubmit}>Submit</button> : null}
          {detail ? <button className="dub-button dub-button-outline" type="button" disabled={saving} onClick={onApprove}>Approve</button> : null}
          {detail ? <button className="dub-button dub-button-outline" type="button" disabled={saving} onClick={onReject}>Reject</button> : null}
        </div>
      </form>
      {onUpload ? (
        <>
        {Array.isArray(detail?.contracts) && detail.contracts.length ? (
          <section className="settings-provider-summary">
            <h3>Provider contracts</h3>
            <div className="detail-list">
              {(detail.contracts as Array<Record<string, unknown>>).map((contract) => (
                <div className="detail-list-row" key={String(contract.id || contract.storage_key || contract.file_name)}>
                  <span>{String(contract.file_name || contract.storage_key || "Provider contract")}</span>
                  {onRemoveContract && contract.id ? <button className="dub-button dub-button-outline" type="button" onClick={() => onRemoveContract(String(contract.id))}>Remove</button> : <strong>{titleCase(contract.document_status || contract.document_type)}</strong>}
                </div>
              ))}
            </div>
          </section>
        ) : null}
        <form className="settings-form" onSubmit={(event) => {
          event.preventDefault();
          const formData = new FormData(event.currentTarget);
          onUpload(formData);
          event.currentTarget.reset();
        }}>
          <label className="settings-form-span">Provider contract<input name="document_file" type="file" required /></label>
          <label className="settings-form-span">Upload note<textarea name="note" rows={3} /></label>
          <button className="dub-button dub-button-outline" type="submit" disabled={saving}>Upload contract</button>
        </form>
        </>
      ) : null}
    </aside>
  );
};
