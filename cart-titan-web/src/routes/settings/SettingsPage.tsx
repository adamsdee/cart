import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { api, patchJson, postJson } from "../../shared/api/client";
import type { ListResponse } from "../../shared/api/types";
import { titleCase } from "../../shared/formatting/format";
import { hasPermission, isHeadOps } from "../../app/access";
import { StaffUsers } from "./StaffUsers";
import { InterstateOptionEditor } from "./InterstateOptionEditor";
import { PricingRuleEditor } from "./PricingRuleEditor";
import { useAuth } from "../../shared/auth/AuthContext";
import { CoverageDirectory } from "./CoveragePanel";
import { FreeDeliveryPolicyDirectory } from "./FreeDeliveryPanel";
import { SettingsRecordEditor } from "./SettingsRecordEditor";
import { PanelHeading, Notice, confirmDiscard, money } from "./SettingsUI";
import "./settings-panels.css";
import { BlockedState, ErrorState, LoadingState } from "../../shared/ui/StateViews";

type SettingsSection = "pricingRules" | "interstatePrices" | "providers" | "coverage" | "deliveryRules" | "freeDelivery" | "fallbackRules" | "sameDayPolicies" | "users" | "integrations";

const sections: Record<SettingsSection, { label: string; list: string; meta: string; detail: (id: string) => string; create?: string; update: (id: string) => string }> = {
  pricingRules: { label: "Pickup & locker prices", list: "/settings/pricing-rules", meta: "/settings/pricing-rules/meta", detail: (id) => `/settings/pricing-rules/${id}`, update: (id) => `/settings/pricing-rules/${id}` },
  interstatePrices: { label: "Interstate prices", create: "/settings/interstate-options", list: "/settings/pricing-rules", meta: "/settings/interstate-options/meta", detail: (id) => `/settings/pricing-rules/${id}`, update: (id) => `/settings/pricing-rules/${id}` },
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
  interstatePrices: ["admin.settings"],
  providers: ["admin.settings", "settings.providers.read"],
  coverage: ["admin.settings", "settings.coverage.read"],
  deliveryRules: ["admin.settings", "settings.delivery_rules.read"],
  freeDelivery: ["admin.settings", "settings.delivery_rules.read"],
  fallbackRules: ["admin.settings", "settings.fallback_rules.read"],
  sameDayPolicies: ["admin.settings", "settings.same_day_policies.read"],
  users: ["admin.settings", "settings.users.read"],
  integrations: ["admin.settings", "settings.integrations.read"],
};

const listTotal = (data: ListResponse | undefined) => Number((data as Record<string, unknown> | undefined)?.total || data?.items?.length || 0);

const settingsCopy: Record<SettingsSection, string> = {
  pricingRules: "Set pickup and locker charges. Saving applies the rate immediately to new checkout quotes.",
  interstatePrices: "Set customer charges for deliveries outside Lagos. Add a flat-rate option for an approved partner or edit an existing price. Saving applies to new quotes for the selected store; existing orders keep their charges. The combined ABC/FEZ fallback uses the higher applicable charge.",
  providers: "Manage delivery partners from one clean directory, then open a provider drawer only when you need to create, edit, or review the record.",
  coverage: "See exactly what Cart Titan currently exposes to checkout, keep visibility separate from serviceability, and prepare the model for future LGA-level geography ingest.",
  deliveryRules: "Manage the live delivery truth in one place: whether an option is allowed, what it costs now, and the history behind each change.",
  freeDelivery: "Control whether Woo checkout gets free delivery, the threshold amount, and the active timeframe without a code change.",
  fallbackRules: "Manage unresolved-area fallback charges explicitly so operators can change fallback behavior without corrupting canonical area rules.",
  sameDayPolicies: "Manage the shared same-day cutoff and active weekdays in one place so availability policy changes do not require many area edits.",
  users: "Manage staff access to Cart. Access management is separate from operational roles.",
  integrations: "Maintain connection records for your team. Recorded status and check times are entered by staff, not live connection checks. Saving or approving a record does not enable or disable an integration.",
};

const joinedLabels = (value: unknown, fallback: string) => {
  if (!Array.isArray(value) || !value.length) return fallback;
  return value.map((item) => titleCase(item)).join(" · ");
};

const historyLabel = (value: unknown) => `${Number(value || 0)} version${Number(value || 0) === 1 ? "" : "s"}`;

const emptySettingsList: ListResponse = { items: [], total: 0 };

export const SettingsPage = () => {
  const { user } = useAuth();
  const [section, setSection] = useState<SettingsSection>("providers");
  const [search, setSearch] = useState("");
  const [activeId, setActiveId] = useState<string | null>(null);
  const config = sections[section];
  const queryClient = useQueryClient();
  const canAccessSection = (key: SettingsSection) => key === "users" ? hasPermission(user, "staff.manage") : isHeadOps(user) || sectionAccess[key].some((permission) => hasPermission(user, permission));
  const visibleSections = (Object.keys(sections) as SettingsSection[]).filter(canAccessSection);
  const effectiveSection = canAccessSection(section) ? section : visibleSections[0];
  const effectiveConfig = effectiveSection ? sections[effectiveSection] : config;
  const countsQuery = useQuery({ queryKey: ["settings", "counts"], enabled: visibleSections.length > 0, queryFn: () => api<Partial<Record<SettingsSection, number>>>("/settings/counts") });
  const listQuery = useQuery({ queryKey: ["settings", section, "list"], enabled: section !== "users" && canAccessSection(section), queryFn: () => api<ListResponse>(config.list), placeholderData: emptySettingsList });
  const metaQuery = useQuery({ queryKey: ["settings", section, "meta"], enabled: section !== "users" && canAccessSection(section), queryFn: () => api<Record<string, unknown>>(config.meta) });
  const detailQuery = useQuery({ queryKey: ["settings", section, activeId], enabled: Boolean(activeId && activeId !== "__new__"), queryFn: () => api<Record<string, unknown>>(config.detail(activeId || "")) });
  const actionMutation = useMutation({
    mutationFn: ({ action, id, payload }: { action: "save" | "submit" | "approve" | "reject" | "create"; id?: string; payload?: unknown }) => {
      if (action === "create" && config.create) return postJson(config.create, payload);
      if (action === "save" && id) return patchJson(config.update(id), payload);
      if (action === "reject" && id) return postJson(`${config.detail(id)}/reject`, payload || { reason: "Rejected from Cart Titan settings" });
      if (action !== "save" && id) return postJson(`${config.detail(id)}/${action}`);
      throw new Error("Unsupported settings action");
    },
    onSuccess: async () => {
      setActiveId(null);
      await queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
  });
  const uploadMutation = useMutation({
    mutationFn: ({ providerCode, formData }: { providerCode: string; formData: FormData }) =>
      api(`/settings/providers/${providerCode}/contracts/upload`, {
        method: "POST",
        body: formData,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
  });
  const removeContractMutation = useMutation({
    mutationFn: ({ providerCode, contractId }: { providerCode: string; contractId: string }) =>
      api(`/settings/providers/${providerCode}/contracts/${contractId}`, { method: "DELETE" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
  });
  const coverageMutation = useMutation({
    mutationFn: (payload: unknown) => patchJson("/settings/coverage", payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
  });
  const bootstrapStatesMutation = useMutation({
    mutationFn: () => postJson("/settings/coverage/reference-states/bootstrap"),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
  });
  const importGeographyMutation = useMutation({
    mutationFn: (payload: unknown) => postJson("/settings/coverage/reference-geography/import", payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
  });
  const freeDeliveryMutation = useMutation({
    mutationFn: (payload: unknown) => patchJson("/settings/free-delivery-policy", payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
  });
  const sectionRows = useMemo(() => {
    const allRows = (listQuery.data?.items || []) as Record<string, unknown>[];
    return section === "pricingRules" ? allRows.filter((row) => ["locker_pickup", "store_pickup"].includes(String(row.fulfillment_method_code))) : section === "interstatePrices" ? allRows.filter((row) => row.scope_type === "interstate_rate") : allRows;
  }, [listQuery.data, section]);
  const rows = useMemo<Array<Record<string, unknown> & { id: string }>>(() => {
    const needle = search.trim().toLowerCase();
    const filteredRows = needle ? sectionRows.filter((row) => JSON.stringify(row).toLowerCase().includes(needle)) : sectionRows;
    return filteredRows.map((row, index) => ({ id: rowId(row) || String(index), ...row }));
  }, [sectionRows, search]);
  const sectionCounts = Object.fromEntries(
    (Object.keys(sections) as SettingsSection[]).map((key) => [key,
      countsQuery.data?.[key] ?? (key === section && section !== "users" && !listQuery.isPlaceholderData && listQuery.isSuccess
        ? (["pricingRules", "interstatePrices"].includes(key) ? sectionRows.length : listTotal(listQuery.data))
        : countsQuery.isError ? "—" : "…"),
    ]),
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
            <button key={key} className={`queue-pill ${section === key ? "active" : ""}`} type="button" onClick={() => { if (key === section || !confirmDiscard()) return; setSection(key); setActiveId(null); setSearch(""); actionMutation.reset(); }}>
              <span>{sections[key].label}</span>
              <strong>{sectionCounts[key]}</strong>
            </button>
          ))}
        </aside>
        <>
          {countsQuery.isError ? <ErrorState message="Settings counts could not be loaded." onRetry={() => void countsQuery.refetch()} /> : null}
          {listQuery.isLoading ? <LoadingState label={`Loading ${config.label}`} /> : null}
          {listQuery.isError ? <ErrorState message={listQuery.error.message} onRetry={() => void listQuery.refetch()} /> : null}
          {listQuery.data && section === "coverage" ? (
            <CoverageDirectory
              rows={rows}
              summary={(listQuery.data as Record<string, unknown>).summary as Record<string, unknown> | undefined}
              search={search}
              saving={coverageMutation.isPending || bootstrapStatesMutation.isPending || importGeographyMutation.isPending}
              meta={metaQuery.data}
              canEdit={hasPermission(user, "admin.settings")}
              error={coverageMutation.error?.message || importGeographyMutation.error?.message || bootstrapStatesMutation.error?.message}
              onSearchChange={setSearch}
              onBootstrap={() => bootstrapStatesMutation.mutateAsync()}
              onImport={(payload) => importGeographyMutation.mutateAsync(payload)}
              onSave={(payload) => coverageMutation.mutateAsync(payload)}
            />
          ) : null}
          {section === "users" && user ? <StaffUsers actor={user} /> : null}
          {listQuery.data && section === "freeDelivery" ? (
            <FreeDeliveryPolicyDirectory
              rows={rows}
              meta={metaQuery.data}
              defaults={(listQuery.data as Record<string, unknown>).defaults as Record<string, unknown> | undefined}
              search={search}
              saving={freeDeliveryMutation.isPending}
              onSearchChange={setSearch}
              allRows={sectionRows}
              canEdit={hasPermission(user, "admin.settings")}
              error={freeDeliveryMutation.error?.message}
              onSave={(payload) => freeDeliveryMutation.mutateAsync(payload)}
            />
          ) : null}
          {listQuery.data && section !== "coverage" && section !== "users" && section !== "freeDelivery" ? (
            <SettingsTableDirectory
              section={section}
              rows={rows}
              search={search}
              canCreate={Boolean(config.create) && hasPermission(user, "admin.settings")}
              onSearchChange={setSearch}
              onCreate={() => { actionMutation.reset(); setActiveId("__new__"); }}
              onOpen={(row) => { actionMutation.reset(); setActiveId(rowId(row)); }}
            />
          ) : null}
        </>
      </section>
      {activeId === "__new__" && section === "interstatePrices" ? (
        <InterstateOptionEditor
          meta={metaQuery.data}
          loading={metaQuery.isLoading}
          error={actionMutation.error?.message || metaQuery.error?.message}
          saving={actionMutation.isPending}
          onClose={() => setActiveId(null)}
          onSave={(payload) => actionMutation.mutate({ action: "create", payload })}
        />
      ) : activeId && (section === "pricingRules" || section === "interstatePrices") ? (
        <PricingRuleEditor
          interstate={section === "interstatePrices"}
          key={activeId}
          detail={detailQuery.data}
          loading={detailQuery.isLoading}
          error={actionMutation.error?.message || detailQuery.error?.message}
          saving={actionMutation.isPending}
          onClose={() => setActiveId(null)}
          onSave={(payload) => actionMutation.mutate({ action: "save", id: activeId, payload })}
        />
      ) : activeId ? (
        <SettingsRecordEditor
          key={`${section}-${activeId}`}
          section={section as "providers" | "deliveryRules" | "fallbackRules" | "sameDayPolicies" | "integrations"}
          isNew={activeId === "__new__"}
          meta={metaQuery.data}
          detail={detailQuery.data}
          loading={activeId !== "__new__" && detailQuery.isLoading}
          error={actionMutation.error?.message || uploadMutation.error?.message || removeContractMutation.error?.message || detailQuery.error?.message}
          canEdit={hasPermission(user, "admin.settings")}
          saving={actionMutation.isPending || uploadMutation.isPending || removeContractMutation.isPending}
          onClose={() => setActiveId(null)}
          onSave={(payload) => actionMutation.mutate({ action: activeId === "__new__" ? "create" : "save", id: activeId, payload })}
          onSubmit={() => actionMutation.mutate({ action: "submit", id: activeId })}
          onApprove={() => actionMutation.mutate({ action: "approve", id: activeId })}
          onReject={(reason) => actionMutation.mutate({ action: "reject", id: activeId, payload: { reason } })}
          onUpload={section === "providers" && activeId !== "__new__" && hasPermission(user, "admin.settings") ? (formData) => uploadMutation.mutateAsync({ providerCode: activeId, formData }) : undefined}
          onRemoveContract={section === "providers" && activeId !== "__new__" && hasPermission(user, "admin.settings") ? (contractId) => removeContractMutation.mutateAsync({ providerCode: activeId, contractId }) : undefined}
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
    interstatePrices: { label: "Interstate prices", title: "Live interstate customer charges", placeholder: "Search carrier, region, store, or charge", columns: ["Carrier and region", "Store", "Charge", "Status", "Last saved by"] },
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
    if (section === "pricingRules" || section === "interstatePrices") {
      return <>
        <td><strong><button type="button" className="settings-link" onClick={() => onOpen(row as Record<string, unknown> & {id:string})}>{String(row.area_label || row.rule_name)}</button></strong><span>{titleCase(row.fulfillment_method_code)}</span></td>
        <td>{String(row.store_code || "").toUpperCase()}</td>
        <td>{money(row.customer_charge_amount)}</td>
        <td>{row.is_active && row.approval_status === "approved" ? "Live" : "Inactive"}</td>
        <td>{String(row.last_updated_by || row.approved_by || "—")}</td>
      </>;
    }
    if (section === "providers") {
      return (
        <>
          <td><strong><button type="button" className="settings-link" onClick={() => onOpen(row as Record<string, unknown> & {id:string})}>{String(row.provider_name || row.provider_code || "-")}</button></strong><span>{titleCase(row.provider_code)}</span></td>
          <td>{joinedLabels(row.service_codes, "No service tags yet")}</td>
          <td>{joinedLabels(row.fulfillment_method_codes, "No fulfillment methods yet")}</td>
          <td><span className="status-chip">{titleCase(row.approval_status)}</span></td>
          <td><strong>{row.is_assignable ? "Ready" : row.is_active === false ? "Inactive" : Number(row.missing_field_count || 0) ? `${Number(row.missing_field_count)} details missing` : "Approval needed"}</strong><span>{joinedLabels(row.missing_fields, "No required fields missing")}</span></td>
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
        <td><strong><button type="button" className="settings-link" onClick={() => onOpen(row as Record<string, unknown> & {id:string})}>{String(row.connection_name || "-")}</button></strong><span>{String(row.connection_code || "")}</span></td>
        <td>{String(row.store_code || "").toUpperCase()}</td>
        <td>{String(row.purpose_label || "-")}</td>
        <td><span className="status-chip">{titleCase(row.status_code)}</span></td>
        <td>{row.last_checked_at ? new Date(String(row.last_checked_at)).toLocaleString("en-NG") : "No check recorded"}</td>
      </>
    );
  };

  const panelCopy = {
    pricingRules: "Set what customers pay for collection. Saving updates new quotes; existing orders keep their recorded charges.",
    interstatePrices: "Review charges by carrier and region before editing a price.",
    providers: "Approval and completed operating details are both needed before assignment.",
    deliveryRules: "See each area's available options and customer charges.",
    fallbackRules: "Fallback charges apply only when an exact delivery area cannot be resolved.",
    sameDayPolicies: "Choose the delivery days and cutoff once for each store.",
    integrations: "Recorded setup details, separate from live connection health.",
  };
  return <section className="settings-ui settings-stack">
    <PanelHeading title={section === "integrations" ? "Connection records" : active.label} copy={panelCopy[section]} action={canCreate ? <button className="settings-action primary" type="button" onClick={onCreate}>{section === "interstatePrices" ? "Add interstate option" : section === "providers" ? "Add delivery partner" : section === "integrations" ? "Add connection record" : "Add fallback rule"}</button> : undefined} />
    <label>Search {active.label.toLowerCase()}<input value={search} onChange={event=>onSearchChange(event.target.value)} placeholder={active.placeholder}/></label>
    {section === "interstatePrices" ? <Notice title="Customer charge is separate from carrier cost">Saving changes new checkout quotes. Carrier costs continue to be recorded through their existing workflow.</Notice> : null}
    {section === "integrations" ? <Notice title="Recorded status is not a live test">Recorded setup can differ from live connection health. Staff-entered check times are not automatic tests.</Notice> : null}
    <div className="settings-table-surface"><table><thead><tr>{active.columns.map(column=><th key={column}>{column}</th>)}<th>Action</th></tr></thead><tbody>{rows.map(row=><tr key={row.id}>
      {renderCells(row)}<td className="settings-row-action"><button className="settings-link" type="button" onClick={()=>onOpen(row)} aria-label="Open details">Open →</button></td>
    </tr>)}</tbody></table>{!rows.length ? <p className="settings-notice">{search ? `No ${active.label.toLowerCase()} match this search.` : `No ${active.label.toLowerCase()} are available.`}</p> : null}</div>
    <p className="settings-count">Showing {rows.length} matching records</p>
    {section === "fallbackRules" ? <Notice title="Unresolved areas only">Exact-area rules take precedence. This guard is preserved when you edit or add a fallback.</Notice> : null}
  </section>;
};
