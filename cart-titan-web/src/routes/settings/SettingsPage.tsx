import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { api, patchJson, postJson } from "../../shared/api/client";
import type { ListResponse } from "../../shared/api/types";
import { titleCase } from "../../shared/formatting/format";
import { hasPermission, isHeadOps } from "../../app/access";
import { PricingRuleEditor } from "./PricingRuleEditor";
import { useAuth } from "../../shared/auth/AuthContext";
import { BlockedState, ErrorState, LoadingState } from "../../shared/ui/StateViews";

type SettingsSection = "pricingRules" | "providers" | "coverage" | "deliveryRules" | "freeDelivery" | "fallbackRules" | "sameDayPolicies" | "users" | "integrations";

const sections: Record<SettingsSection, { label: string; list: string; meta: string; detail: (id: string) => string; create?: string; update: (id: string) => string }> = {
  pricingRules: { label: "Pickup & locker prices", list: "/settings/pricing-rules", meta: "/settings/pricing-rules/meta", detail: (id) => `/settings/pricing-rules/${id}`, update: (id) => `/settings/pricing-rules/${id}` },
  providers: { label: "Delivery partners", list: "/settings/providers", meta: "/settings/providers/meta", detail: (id) => `/settings/providers/${id}`, create: "/settings/providers", update: (id) => `/settings/providers/${id}` },
  coverage: { label: "Coverage", list: "/settings/coverage", meta: "/settings/coverage/meta", detail: () => "/settings/coverage", update: () => "/settings/coverage" },
  deliveryRules: { label: "Delivery rules", list: "/settings/delivery-rules", meta: "/settings/delivery-rules/meta", detail: (id) => `/settings/delivery-rules/${id}`, update: (id) => `/settings/delivery-rules/${id}` },
  freeDelivery: { label: "Free delivery", list: "/settings/free-delivery-policy", meta: "/settings/free-delivery-policy/meta", detail: (id) => `/settings/free-delivery-policy/${id}`, update: () => "/settings/free-delivery-policy" },
  fallbackRules: { label: "Fallback rules", list: "/settings/fallback-rules", meta: "/settings/fallback-rules/meta", detail: (id) => `/settings/fallback-rules/${id}`, create: "/settings/fallback-rules", update: (id) => `/settings/fallback-rules/${id}` },
  sameDayPolicies: { label: "Same-day policy", list: "/settings/same-day-policies", meta: "/settings/same-day-policies/meta", detail: (id) => `/settings/same-day-policies/${id}`, update: (id) => `/settings/same-day-policies/${id}` },
  users: { label: "Users", list: "/settings/users", meta: "/settings/users/meta", detail: () => "/settings/users", create: "/settings/users", update: () => "/settings/users" },
  integrations: { label: "Integrations", list: "/settings/integrations", meta: "/settings/integrations/meta", detail: (id) => `/settings/integrations/${id}`, create: "/settings/integrations", update: (id) => `/settings/integrations/${id}` },
};

const rowId = (row: Record<string, unknown>) => String(row.id || row.user_id || row.provider_code || row.code || row.rule_id || row.integration_id || row.email || "");

const sectionAccess: Record<SettingsSection, string[]> = {
  pricingRules: ["admin.settings"],
  providers: ["admin.settings", "settings.providers.read"],
  coverage: ["admin.settings", "settings.coverage.read"],
  deliveryRules: ["admin.settings", "settings.delivery_rules.read"],
  freeDelivery: ["admin.settings", "settings.delivery_rules.read"],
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

const money = (value: unknown) => {
  if (value === null || value === undefined || value === "") return "-";
  return `N${Number(value).toLocaleString("en-NG", { maximumFractionDigits: 2 })}`;
};

const listTotal = (data: ListResponse | undefined) => Number((data as Record<string, unknown> | undefined)?.total || data?.items?.length || 0);

const settingsCopy: Record<SettingsSection, string> = {
  pricingRules: "Set pickup and locker charges. Saving applies the rate immediately to new checkout quotes.",
  providers: "Manage delivery partners from one clean directory, then open a provider drawer only when you need to create, edit, or review the record.",
  coverage: "See exactly what Cart Titan currently exposes to checkout, keep visibility separate from serviceability, and prepare the model for future LGA-level geography ingest.",
  deliveryRules: "Manage the live delivery truth in one place: whether an option is allowed, what it costs now, and the history behind each change.",
  freeDelivery: "Control whether Woo checkout gets free delivery, the threshold amount, and the active timeframe without a code change.",
  fallbackRules: "Manage unresolved-area fallback charges explicitly so operators can change fallback behavior without corrupting canonical area rules.",
  sameDayPolicies: "Manage the shared same-day cutoff and active weekdays in one place so availability policy changes do not require many area edits.",
  users: "Create internal Cart Titan users without leaving the settings workspace. Access stays locked behind the same admin gate that protects the rest of this page.",
  integrations: "Maintain connection records for your team. Recorded status and check times are entered by staff, not live connection checks. Saving or approving a record does not enable or disable an integration.",
};

const joinedLabels = (value: unknown, fallback: string) => {
  if (!Array.isArray(value) || !value.length) return fallback;
  return value.map((item) => titleCase(item)).join(" · ");
};

const historyLabel = (value: unknown) => `${Number(value || 0)} version${Number(value || 0) === 1 ? "" : "s"}`;

const datetimeInputValue = (value: unknown) => {
  if (!value) return "";
  const date = new Date(String(value));
  if (Number.isNaN(date.getTime())) return "";
  return date.toISOString().slice(0, 16);
};

const apiDatetimeValue = (value: FormDataEntryValue | null) => {
  const text = String(value || "").trim();
  if (!text) return null;
  const date = new Date(text);
  return Number.isNaN(date.getTime()) ? null : date.toISOString();
};

const emptySettingsList: ListResponse = { items: [], total: 0 };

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
  const listQuery = useQuery({ queryKey: ["settings", section, "list"], queryFn: () => api<ListResponse>(config.list), placeholderData: emptySettingsList });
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
  const freeDeliveryMutation = useMutation({
    mutationFn: (payload: unknown) => patchJson("/settings/free-delivery-policy", payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings", "freeDelivery"] });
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
    const allRows = (listQuery.data?.items || []) as Record<string, unknown>[];
    const rawRows = section === "pricingRules" ? allRows.filter((row) => ["locker_pickup", "store_pickup"].includes(String(row.fulfillment_method_code))) : allRows;
    const needle = search.trim().toLowerCase();
    const filteredRows = needle ? rawRows.filter((row) => JSON.stringify(row).toLowerCase().includes(needle)) : rawRows;
    return filteredRows.map((row, index) => ({ id: rowId(row) || String(index), ...row }));
  }, [listQuery.data, search, section]);
  const sectionCounts = useMemo(
    () =>
      Object.fromEntries(
        (Object.keys(sections) as SettingsSection[]).map((key) => [key, key === section ? listTotal(listQuery.data) : 0]),
      ) as Record<SettingsSection, number>,
    [listQuery.data, section],
  );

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
      <header className="dub-topbar">
        <div>
          <div className="dub-pill-row">
            <span className="dub-feature-pill dub-pill-green">Admin settings</span>
            <span className="dub-feature-pill dub-pill-violet">{effectiveConfig.label}</span>
          </div>
          <h1 className="dub-display dub-display-wide">Operational settings and routing control.</h1>
          <p className="dub-lead">{settingsCopy[section]}</p>
        </div>
      </header>
      <section className="queue-layout settings-layout">
        <aside className="queue-rail">
          {visibleSections.map((key) => (
            <button key={key} className={`queue-pill ${section === key ? "active" : ""}`} type="button" onClick={() => { setSection(key); setActiveId(null); }}>
              <span>{sections[key].label}</span>
              <strong>{sectionCounts[key]}</strong>
            </button>
          ))}
        </aside>
        <>
          {listQuery.isLoading ? <LoadingState label={`Loading ${config.label}`} /> : null}
          {listQuery.isError ? <ErrorState message={listQuery.error.message} onRetry={() => void listQuery.refetch()} /> : null}
          {listQuery.data && section === "coverage" ? (
            <CoverageDirectory
              rows={rows}
              summary={(listQuery.data as Record<string, unknown>).summary as Record<string, unknown> | undefined}
              search={search}
              saving={coverageMutation.isPending || bootstrapStatesMutation.isPending || importGeographyMutation.isPending}
              geographyPayload={geographyPayload}
              onSearchChange={setSearch}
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
            />
          ) : null}
          {listQuery.data && section === "users" ? (
            <UsersDirectory
              rows={rows}
              meta={metaQuery.data}
              search={search}
              userForm={userForm}
              passwordDraft={passwordDraft}
              lastCreatedUser={lastCreatedUser}
              saving={passwordDraftMutation.isPending || createUserMutation.isPending}
              onSearchChange={setSearch}
              onUserFormChange={(nextForm) => {
                setUserForm(nextForm);
                setPasswordDraft(null);
              }}
              onGeneratePassword={() => passwordDraftMutation.mutate()}
              onCreateUser={() => createUserMutation.mutate()}
            />
          ) : null}
          {listQuery.data && section === "freeDelivery" ? (
            <FreeDeliveryPolicyDirectory
              rows={rows}
              meta={metaQuery.data}
              defaults={(listQuery.data as Record<string, unknown>).defaults as Record<string, unknown> | undefined}
              search={search}
              saving={freeDeliveryMutation.isPending}
              onSearchChange={setSearch}
              onSave={(payload) => freeDeliveryMutation.mutate(payload)}
            />
          ) : null}
          {listQuery.data && section !== "coverage" && section !== "users" && section !== "freeDelivery" ? (
            <SettingsTableDirectory
              section={section}
              rows={rows}
              search={search}
              canCreate={Boolean(config.create)}
              onSearchChange={setSearch}
              onCreate={() => setActiveId("__new__")}
              onOpen={(row) => setActiveId(rowId(row))}
            />
          ) : null}
        </>
      </section>
      {activeId && section === "pricingRules" ? (
        <PricingRuleEditor
          key={activeId}
          detail={detailQuery.data}
          loading={detailQuery.isLoading}
          error={actionMutation.error?.message || detailQuery.error?.message}
          saving={actionMutation.isPending}
          onClose={() => setActiveId(null)}
          onSave={(payload) => actionMutation.mutate({ action: "save", id: activeId, payload })}
        />
      ) : activeId ? (
        <SettingsDetail
          recordOnly={section === "integrations"}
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

const SettingsTableDirectory = ({
  section,
  rows,
  search,
  canCreate,
  onSearchChange,
  onCreate,
  onOpen,
}: {
  section: Exclude<SettingsSection, "coverage" | "users" | "freeDelivery">;
  rows: Array<Record<string, unknown> & { id: string }>;
  search: string;
  canCreate: boolean;
  onSearchChange: (value: string) => void;
  onCreate: () => void;
  onOpen: (row: Record<string, unknown> & { id: string }) => void;
}) => {
  const config: Record<typeof section, { label: string; title: string; placeholder: string; newLabel?: string; columns: string[] }> = {
    pricingRules: { label: "Pickup & locker prices", title: "Live pickup and locker charges", placeholder: "Search location, store, or charge", columns: ["Location", "Store", "Charge", "Status", "Last saved by"] },
    providers: {
      label: "Delivery partners",
      title: "Provider directory",
      placeholder: "Search provider, code, service, or fulfillment method",
      columns: ["Provider", "Services", "Fulfillment", "Approval", "Readiness"],
    },
    deliveryRules: {
      label: "Delivery rules",
      title: "Live area, allowance, and charge rules",
      placeholder: "Search area, service level, group, store, or charge",
      columns: ["Area", "Option", "Charge", "Allowed", "History"],
    },
    fallbackRules: {
      label: "Fallback rules",
      title: "Unresolved-area delivery fallback charges",
      placeholder: "Search state, zone, service level, store, or charge",
      newLabel: "New fallback",
      columns: ["Scope", "Option", "Charge", "Guard", "History"],
    },
    sameDayPolicies: {
      label: "Same-day policy",
      title: "Shared same-day cutoff and weekday rules",
      placeholder: "Search store, cutoff, timezone, or weekday",
      columns: ["Store", "Service", "Cutoff", "Weekdays", "History"],
    },
    integrations: {
      label: "Integrations",
      title: "Connection records",
      placeholder: "Search connection, purpose, store, or recorded status",
      columns: ["Connection", "Store", "Purpose", "Recorded status", "Recorded check time"],
    },
  };
  const active = config[section];
  const renderCells = (row: Record<string, unknown>) => {
    if (section === "pricingRules") {
      return <>
        <td><strong>{String(row.area_label || row.rule_name)}</strong><span>{titleCase(row.fulfillment_method_code)}</span></td>
        <td>{String(row.store_code || "").toUpperCase()}</td>
        <td>{money(row.customer_charge_amount)}</td>
        <td>{row.is_active && row.approval_status === "approved" ? "Live" : "Inactive"}</td>
        <td>{String(row.last_updated_by || row.approved_by || "—")}</td>
      </>;
    }
    if (section === "providers") {
      return (
        <>
          <td><strong>{String(row.provider_name || row.provider_code || "-")}</strong><span>{titleCase(row.provider_code)}</span></td>
          <td>{joinedLabels(row.service_codes, "No service tags yet")}</td>
          <td>{joinedLabels(row.fulfillment_method_codes, "No fulfillment methods yet")}</td>
          <td><span className="status-chip">{titleCase(row.approval_status)}</span></td>
          <td><strong>{row.is_assignable ? "Ready" : `${Number(row.missing_field_count || 0)} gaps`}</strong><span>{joinedLabels(row.missing_fields, "No required fields missing")}</span></td>
        </>
      );
    }
    if (section === "deliveryRules") {
      return (
        <>
          <td><strong>{String(row.delivery_area_label || row.area_label || "-")}</strong><span>{String(row.delivery_area_code || row.area_code || "")} · {String(row.store_code || "").toUpperCase()}</span></td>
          <td>{titleCase(row.service_level_code || row.fulfillment_method_code)}</td>
          <td>{money(row.customer_charge_amount)}</td>
          <td><span className="status-chip">{row.is_allowed === false ? "Blocked" : "Allowed"}</span></td>
          <td>{historyLabel(row.price_history_count || row.history_count)}</td>
        </>
      );
    }
    if (section === "fallbackRules") {
      return (
        <>
          <td><strong>{String(row.scope_type) === "zone" ? titleCase(row.geopolitical_zone_code) : String(row.state_code || "-")}</strong><span>{String(row.store_code || "").toUpperCase()} · {titleCase(row.scope_type)}</span></td>
          <td>{titleCase(row.service_level_code)}</td>
          <td>{money(row.customer_charge_amount)}</td>
          <td><span className="status-chip">{row.requires_unresolved_area ? "Unresolved only" : "Unsafe"}</span></td>
          <td>{historyLabel(row.history_count)}</td>
        </>
      );
    }
    if (section === "sameDayPolicies") {
      const weekdays = Array.isArray(row.weekday_numbers) ? row.weekday_numbers.map((day) => ({ 1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu", 5: "Fri", 6: "Sat", 7: "Sun" })[Number(day)] || String(day)).join(" · ") : "-";
      return (
        <>
          <td><strong>{String(row.store_code || "").toUpperCase()}</strong><span>{String(row.timezone_name || "")}</span></td>
          <td>{titleCase(row.service_level_code)}</td>
          <td>{String(row.cutoff_time_local || "-")}</td>
          <td>{weekdays}</td>
          <td>{historyLabel(row.history_count)}</td>
        </>
      );
    }
    return (
      <>
        <td><strong>{String(row.connection_name || "-")}</strong><span>{String(row.connection_code || "")}</span></td>
        <td>{String(row.store_code || "").toUpperCase()}</td>
        <td>{String(row.purpose_label || "-")}</td>
        <td><span className="status-chip">{titleCase(row.status_code)}</span></td>
        <td>{row.last_checked_at ? new Date(String(row.last_checked_at)).toLocaleString("en-NG") : "No check recorded"}</td>
      </>
    );
  };

  return (
    <section className="settings-directory">
      <form className="search-card settings-search" onSubmit={(event) => event.preventDefault()}>
        <input value={search} onChange={(event) => onSearchChange(event.target.value)} placeholder={active.placeholder} />
        <button className="dub-button dub-button-outline" type="submit">Search</button>
      </form>
      <section className="dub-card table-card">
        <div className="dub-card-head">
          <div>
            <p className="dub-card-label">{active.label}</p>
            <h3 className="dub-heading-sm">{active.title}</h3>
          </div>
          {canCreate ? <div className="settings-directory-actions"><button className="dub-button dub-button-primary" type="button" onClick={onCreate}>{active.newLabel || "New"}</button></div> : null}
        </div>
        {rows.length ? (
          <>
            <div className="dub-table-wrap">
              <table className="dub-table provider-table settings-directory-table">
                <thead>
                  <tr>{active.columns.map((column) => <th key={column}>{column}</th>)}</tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr className="provider-table-row" key={row.id} tabIndex={0} role="button" onClick={() => onOpen(row)} onKeyDown={(event) => {
                      if (event.key !== "Enter" && event.key !== " ") return;
                      event.preventDefault();
                      onOpen(row);
                    }}>
                      {renderCells(row)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="settings-table-footer"><span className="dub-mono">Rows {rows.length ? 1 : 0}-{rows.length} of {rows.length}</span></div>
          </>
        ) : (
          <>
            <div className="empty-copy">{search ? `No ${active.label.toLowerCase()} match this search yet.` : `No ${active.label.toLowerCase()} have been loaded yet.`}</div>
            <div className="settings-table-footer"><span className="dub-mono">Rows 0-0 of 0</span></div>
          </>
        )}
      </section>
    </section>
  );
};

const CoverageDirectory = ({
  rows,
  summary,
  search,
  saving,
  geographyPayload,
  onSearchChange,
  onGeographyPayloadChange,
  onBootstrapStates,
  onImportGeography,
  onToggle,
}: {
  rows: Array<Record<string, unknown> & { id: string }>;
  summary?: Record<string, unknown>;
  search: string;
  saving: boolean;
  geographyPayload: string;
  onSearchChange: (value: string) => void;
  onGeographyPayloadChange: (value: string) => void;
  onBootstrapStates: () => void;
  onImportGeography: () => void;
  onToggle: (row: Record<string, unknown>, field: "visible" | "serviceable") => void;
}) => {
  const [drawerOpen, setDrawerOpen] = useState(false);

  return (
    <div className="settings-directory">
      <form className="search-card settings-search" onSubmit={(event) => event.preventDefault()}>
        <input value={search} onChange={(event) => onSearchChange(event.target.value)} placeholder="Search store, area, state, LGA, or mapping scope" />
        <button className="dub-button dub-button-outline" type="submit">Search</button>
        <button className="dub-button dub-button-primary" type="button" onClick={() => setDrawerOpen(true)}>Import geography</button>
      </form>
      <section className="dub-card table-card">
        <div className="dub-card-head">
          <div>
            <p className="dub-card-label">Coverage</p>
            <h3 className="dub-heading-sm">Storefront-visible serviceable locations</h3>
          </div>
          <div className="settings-pills">
            <span className="dub-feature-pill">{Number(summary?.delivery_area_count || 0)} areas</span>
            <span className="dub-feature-pill">{Number(summary?.coverage_row_count || 0)} stored coverage rows</span>
            <span className="dub-feature-pill">{Number(summary?.reference_lga_count || 0)} reference LGAs</span>
          </div>
        </div>
        {rows.length ? (
          <div className="dub-table-wrap">
            <table className="dub-table provider-table settings-directory-table">
              <thead>
                <tr>
                  <th>Location</th>
                  <th>State</th>
                  <th>Delivery area</th>
                  <th>Visible</th>
                  <th>Serviceable</th>
                  <th>Posture</th>
                  <th>Zone</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr className="provider-table-row" key={row.id}>
                    <td><strong>{String(row.reference_lga_name || row.delivery_area_label || "-")}</strong><span>{String(row.reference_lga_code || row.delivery_area_code || "")}</span></td>
                    <td>{String(row.state_name || row.state_code || "-")}</td>
                    <td>{String(row.delivery_area_label || row.delivery_area_code || "-")}</td>
                    <td><button className="queue-pill compact-btn" type="button" disabled={saving} onClick={() => onToggle(row, "visible")}>{boolLabel(row.visible)}</button></td>
                    <td><button className="queue-pill compact-btn" type="button" disabled={saving} onClick={() => onToggle(row, "serviceable")}>{boolLabel(row.serviceable)}</button></td>
                    <td>{titleCase(row.resolution_posture)}</td>
                    <td>{titleCase(row.geopolitical_zone_code)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <div className="empty-copy">No coverage records match this search yet.</div>}
        <div className="settings-table-footer"><span className="dub-mono">Rows {rows.length ? 1 : 0}-{rows.length} of {rows.length}</span></div>
      </section>
      {drawerOpen ? (
        <aside className="drawer settings-drawer">
          <div className="dub-card-head">
            <div>
              <p className="dub-card-label">Coverage</p>
              <h2 className="dub-heading-sm">Reference geography refresh</h2>
            </div>
            <button className="icon-btn" type="button" onClick={() => setDrawerOpen(false)} aria-label="Close geography import">x</button>
          </div>
          <form className="settings-form settings-drawer-form" onSubmit={(event) => {
            event.preventDefault();
            onImportGeography();
            setDrawerOpen(false);
          }}>
            <p className="muted-copy">Expected shape: <code>{"{\"states\":[...],\"lgas\":[...]}"}</code>. Use this only for the infrequent geography refresh path, not day-to-day coverage edits.</p>
            <textarea rows={10} value={geographyPayload} onChange={(event) => onGeographyPayloadChange(event.target.value)} placeholder='{"states":[{"state_code":"LA","state_name":"Lagos","geopolitical_zone_code":"south_west"}],"lgas":[{"state_code":"LA","lga_code":"eti_osa","lga_name":"Eti-Osa"}]}' />
            <div className="settings-form-actions">
              <button className="dub-button dub-button-outline" type="button" disabled={saving} onClick={onBootstrapStates}>Bootstrap states</button>
              <button className="dub-button dub-button-primary" type="submit" disabled={saving || !geographyPayload.trim()}>Import geography JSON</button>
            </div>
          </form>
        </aside>
      ) : null}
    </div>
  );
};

const FreeDeliveryPolicyDirectory = ({
  rows,
  meta,
  defaults,
  search,
  saving,
  onSearchChange,
  onSave,
}: {
  rows: Array<Record<string, unknown> & { id: string }>;
  meta?: Record<string, unknown>;
  defaults?: Record<string, unknown>;
  search: string;
  saving: boolean;
  onSearchChange: (value: string) => void;
  onSave: (payload: unknown) => void;
}) => {
  const [editingPolicy, setEditingPolicy] = useState<(Record<string, unknown> & { id?: string }) | null>(null);
  const storeOptions = ((meta?.store_options as Array<Option | string | Record<string, unknown>> | undefined) || [{ value: "trr", label: "TRR" }]).map(optionLabel);
  const channelOptions = ((meta?.channel_options as Array<Option | string | Record<string, unknown>> | undefined) || [{ value: "woocommerce", label: "WooCommerce" }]).map(optionLabel);
  const currencyOptions = ((meta?.currency_options as Array<Option | string | Record<string, unknown>> | undefined) || [{ value: "NGN", label: "NGN" }]).map(optionLabel);
  const defaultStore = storeOptions[0]?.value || "trr";
  const defaultChannel = channelOptions[0]?.value || "woocommerce";
  const defaultCurrency = String(defaults?.currency_code || currencyOptions[0]?.value || "NGN");
  const defaultThreshold = String(defaults?.threshold_amount || "120000.00");
  const newPolicySeed = {
    id: "__new__",
    policy_name: "Free delivery threshold",
    store_code: defaultStore,
    channel_code: defaultChannel,
    is_enabled: defaults?.is_enabled === true,
    threshold_amount: defaultThreshold,
    currency_code: defaultCurrency,
    effective_from: null,
    effective_to: null,
    notes: "",
  };

  return (
    <div className="settings-directory">
      <form className="search-card settings-search" onSubmit={(event) => event.preventDefault()}>
        <input value={search} onChange={(event) => onSearchChange(event.target.value)} placeholder="Search store, channel, threshold, or policy status" />
        <button className="dub-button dub-button-outline" type="submit">Search</button>
        <button className="dub-button dub-button-primary" type="button" onClick={() => setEditingPolicy(newPolicySeed)}>Add</button>
      </form>
      <section className="dub-card table-card">
        <div className="dub-card-head">
          <div>
            <p className="dub-card-label">Free delivery</p>
            <h3 className="dub-heading-sm">Storefront checkout policies</h3>
          </div>
          <div className="settings-pills">
            <span className="dub-feature-pill">Default {defaultThreshold} {defaultCurrency}</span>
            <span className="dub-feature-pill">{defaults?.is_enabled ? "Enabled by default" : "Off until enabled"}</span>
          </div>
        </div>
        {rows.length ? (
          <div className="dub-table-wrap">
            <table className="dub-table provider-table settings-directory-table">
              <thead>
                <tr>
                  <th>Policy</th>
                  <th>Status</th>
                  <th>Threshold</th>
                  <th>Timeframe</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => {
                  const from = row.effective_from ? new Date(String(row.effective_from)).toLocaleString("en-NG") : "Now";
                  const to = row.effective_to ? new Date(String(row.effective_to)).toLocaleString("en-NG") : "No end";
                  return (
                    <tr className="provider-table-row" key={row.id} tabIndex={0} role="button" onClick={() => setEditingPolicy(row)} onKeyDown={(event) => {
                      if (event.key !== "Enter" && event.key !== " ") return;
                      event.preventDefault();
                      setEditingPolicy(row);
                    }}>
                      <td><strong>{String(row.policy_name || row.store_code || "Free delivery")}</strong><span>{String(row.store_code || "").toUpperCase()} · {titleCase(row.channel_code)}</span></td>
                      <td><span className="status-chip">{row.is_enabled ? "On" : "Off"}</span></td>
                      <td>{String(row.threshold_amount || defaultThreshold)} {String(row.currency_code || defaultCurrency)}</td>
                      <td>{from} to {to}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : <div className="empty-copy">No free delivery policies have been loaded yet.</div>}
        <div className="settings-table-footer"><span className="dub-mono">Rows {rows.length ? 1 : 0}-{rows.length} of {rows.length}</span></div>
      </section>
      {editingPolicy ? (
        <FreeDeliveryPolicyDrawer
          formSeed={editingPolicy}
          storeOptions={storeOptions}
          channelOptions={channelOptions}
          currencyOptions={currencyOptions}
          defaultStore={defaultStore}
          defaultChannel={defaultChannel}
          defaultCurrency={defaultCurrency}
          defaultThreshold={defaultThreshold}
          saving={saving}
          onClose={() => setEditingPolicy(null)}
          onSave={(payload) => {
            onSave(payload);
            setEditingPolicy(null);
          }}
        />
      ) : null}
    </div>
  );
};

const FreeDeliveryPolicyDrawer = ({
  formSeed,
  storeOptions,
  channelOptions,
  currencyOptions,
  defaultStore,
  defaultChannel,
  defaultCurrency,
  defaultThreshold,
  saving,
  onClose,
  onSave,
}: {
  formSeed: Record<string, unknown>;
  storeOptions: Option[];
  channelOptions: Option[];
  currencyOptions: Option[];
  defaultStore: string;
  defaultChannel: string;
  defaultCurrency: string;
  defaultThreshold: string;
  saving: boolean;
  onClose: () => void;
  onSave: (payload: unknown) => void;
}) => (
  <aside className="drawer settings-drawer">
    <div className="dub-card-head">
      <div>
        <p className="dub-card-label">Free delivery</p>
        <h2 className="dub-heading-sm">{formSeed.id === "__new__" ? "Add checkout threshold control" : "Edit checkout threshold control"}</h2>
      </div>
      <button className="icon-btn" type="button" onClick={onClose} aria-label="Close free delivery policy">x</button>
    </div>
    <form className="settings-form settings-drawer-form" key={String(formSeed.id || "__new__")} onSubmit={(event) => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      onSave({
        policy_name: String(form.get("policy_name") || "Free delivery threshold"),
        store_code: String(form.get("store_code") || defaultStore),
        channel_code: String(form.get("channel_code") || defaultChannel),
        is_enabled: form.get("is_enabled") === "true",
        threshold_amount: String(form.get("threshold_amount") || defaultThreshold),
        currency_code: String(form.get("currency_code") || defaultCurrency),
        effective_from: apiDatetimeValue(form.get("effective_from")),
        effective_to: apiDatetimeValue(form.get("effective_to")),
        notes: String(form.get("notes") || "") || null,
      });
    }}>
      <div className="settings-form-grid">
        <label className="settings-form-span">Policy name<input name="policy_name" defaultValue={String(formSeed.policy_name || "Free delivery threshold")} required /></label>
        <label>Store<select name="store_code" defaultValue={String(formSeed.store_code || defaultStore)} required>
          {storeOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select></label>
        <label>Channel<select name="channel_code" defaultValue={String(formSeed.channel_code || defaultChannel)} required>
          {channelOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select></label>
        <div className="settings-toggle-field">
          <span className="settings-provider-label">Status</span>
          <input name="is_enabled" type="hidden" value={formSeed.is_enabled ? "true" : "false"} />
          <div className="settings-toggle-buttons" role="group" aria-label="Free delivery status">
            <button className={`queue-pill compact-btn ${formSeed.is_enabled ? "active" : ""}`} type="button" onClick={(event) => {
              const form = event.currentTarget.form;
              const input = form?.elements.namedItem("is_enabled") as HTMLInputElement | null;
              if (input) input.value = "true";
              event.currentTarget.parentElement?.querySelectorAll("button").forEach((button) => button.classList.toggle("active", button === event.currentTarget));
            }}>On</button>
            <button className={`queue-pill compact-btn ${!formSeed.is_enabled ? "active" : ""}`} type="button" onClick={(event) => {
              const form = event.currentTarget.form;
              const input = form?.elements.namedItem("is_enabled") as HTMLInputElement | null;
              if (input) input.value = "false";
              event.currentTarget.parentElement?.querySelectorAll("button").forEach((button) => button.classList.toggle("active", button === event.currentTarget));
            }}>Off</button>
          </div>
        </div>
        <label>Threshold<input name="threshold_amount" type="number" min="1" step="0.01" defaultValue={String(formSeed.threshold_amount || defaultThreshold)} required /></label>
        <label>Currency<select name="currency_code" defaultValue={String(formSeed.currency_code || defaultCurrency)} required>
          {currencyOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select></label>
        <label>Starts<input name="effective_from" type="datetime-local" defaultValue={datetimeInputValue(formSeed.effective_from)} /></label>
        <label>Ends<input name="effective_to" type="datetime-local" defaultValue={datetimeInputValue(formSeed.effective_to)} /></label>
        <label className="settings-form-span">Notes<textarea name="notes" rows={5} defaultValue={String(formSeed.notes || "")} /></label>
      </div>
      <div className="settings-form-actions">
        <button className="dub-button dub-button-outline" type="button" onClick={onClose}>Cancel</button>
        <button className="dub-button dub-button-primary" type="submit" disabled={saving}>Save free delivery policy</button>
      </div>
    </form>
  </aside>
);

const UsersDirectory = ({
  rows,
  meta,
  search,
  userForm,
  passwordDraft,
  lastCreatedUser,
  saving,
  onSearchChange,
  onUserFormChange,
  onGeneratePassword,
  onCreateUser,
}: {
  rows: Array<Record<string, unknown> & { id: string }>;
  meta?: Record<string, unknown>;
  search: string;
  userForm: { first_name: string; last_name: string; email: string; role_codes: string[]; send_welcome_email: boolean; is_active: boolean };
  passwordDraft: { draft_token: string; temporary_password: string } | null;
  lastCreatedUser: Record<string, unknown> | null;
  saving: boolean;
  onSearchChange: (value: string) => void;
  onUserFormChange: (value: { first_name: string; last_name: string; email: string; role_codes: string[]; send_welcome_email: boolean; is_active: boolean }) => void;
  onGeneratePassword: () => void;
  onCreateUser: () => void;
}) => {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const roleOptions = ((meta?.role_options as Array<Option | string | Record<string, unknown>> | undefined) || []).map(optionLabel);
  const canGenerate = Boolean(userForm.first_name.trim() && userForm.last_name.trim() && userForm.email.trim() && userForm.role_codes.length);
  const updateRoles = (roleCode: string, checked: boolean) => {
    const nextRoles = checked ? [...new Set([...userForm.role_codes, roleCode])] : userForm.role_codes.filter((code) => code !== roleCode);
    onUserFormChange({ ...userForm, role_codes: nextRoles });
  };

  return (
    <div className="settings-directory ct-users-shell">
      <form className="search-card settings-search" onSubmit={(event) => event.preventDefault()}>
        <input value={search} onChange={(event) => onSearchChange(event.target.value)} placeholder="Search by name or email" />
        <button className="dub-button dub-button-outline" type="button">Search</button>
        <button className="dub-button dub-button-primary" type="button" onClick={() => setDrawerOpen(true)}>Add</button>
      </form>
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
      <section className="dub-card table-card">
        <div className="dub-card-head">
          <div>
            <p className="dub-card-label">Users</p>
            <h3 className="dub-heading-sm">User directory</h3>
          </div>
          <button className="dub-button dub-button-primary" type="button" onClick={() => setDrawerOpen(true)}>Add user</button>
        </div>
        {rows.length ? (
          <div className="dub-table-wrap">
            <table className="dub-table provider-table settings-directory-table">
              <thead>
                <tr>
                  <th>User</th>
                  <th>Roles</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr className="provider-table-row" key={row.id}>
                    <td><strong>{String(row.name || `${row.first_name || ""} ${row.last_name || ""}`.trim() || row.email)}</strong><span>{String(row.email || "")}</span></td>
                    <td>{Array.isArray(row.role_codes) ? row.role_codes.map(String).join(" · ") : "-"}</td>
                    <td><span className="status-chip">{titleCase(row.status || (row.is_active ? "active" : "inactive"))}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <div className="empty-copy">No users match this search yet.</div>}
        <div className="settings-table-footer"><span className="dub-mono">Rows {rows.length ? 1 : 0}-{rows.length} of {rows.length}</span></div>
      </section>
      {drawerOpen ? (
        <aside className="drawer settings-drawer">
          <div className="dub-card-head">
            <div>
              <p className="dub-card-label">Users</p>
              <h2 className="dub-heading-sm">Create internal Cart Titan access</h2>
            </div>
            <button className="icon-btn" type="button" onClick={() => setDrawerOpen(false)} aria-label="Close user form">x</button>
          </div>
          <form className="settings-form settings-drawer-form" onSubmit={(event) => {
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
              <button className="dub-button dub-button-outline" type="button" onClick={() => setDrawerOpen(false)}>Cancel</button>
              <button className="dub-button dub-button-outline" type="button" disabled={saving || !canGenerate} onClick={onGeneratePassword}>Generate password</button>
              <button className="dub-button dub-button-primary" type="submit" disabled={saving || !passwordDraft}>Create user and send invite</button>
            </div>
          </form>
        </aside>
      ) : null}
    </div>
  );
};

const SettingsDetail = ({
  recordOnly = false,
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
  recordOnly?: boolean;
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
      {recordOnly ? <p className="empty-copy">This is a connection record. Its status, enabled flag and credential notes are recorded information. Saving or approving it does not test the connection, change credentials, or control live provider activity.</p> : null}
      <form className="settings-form" onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const payload = String(form.get("payload") || "{}");
        onSave(JSON.parse(payload));
      }}>
        <label className="settings-form-span">Payload JSON<textarea name="payload" rows={18} value={rawValue} onChange={(event) => setRaw(event.target.value)} /></label>
        <div className="settings-form-actions">
          <button className="dub-button dub-button-primary" type="submit" disabled={saving || (!detail && !canCreate)}>{recordOnly ? "Save record" : "Save"}</button>
          {detail ? <button className="dub-button dub-button-outline" type="button" disabled={saving} onClick={onSubmit}>{recordOnly ? "Submit record" : "Submit"}</button> : null}
          {detail ? <button className="dub-button dub-button-outline" type="button" disabled={saving} onClick={onApprove}>{recordOnly ? "Approve record" : "Approve"}</button> : null}
          {detail ? <button className="dub-button dub-button-outline" type="button" disabled={saving} onClick={onReject}>{recordOnly ? "Reject record" : "Reject"}</button> : null}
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
