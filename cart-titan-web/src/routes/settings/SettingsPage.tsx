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

type SettingsSection = "providers" | "deliveryRules" | "fallbackRules" | "sameDayPolicies" | "integrations";

const sections: Record<SettingsSection, { label: string; list: string; meta: string; detail: (id: string) => string; create?: string; update: (id: string) => string }> = {
  providers: { label: "Delivery partners", list: "/settings/providers", meta: "/settings/providers/meta", detail: (id) => `/settings/providers/${id}`, create: "/settings/providers", update: (id) => `/settings/providers/${id}` },
  deliveryRules: { label: "Delivery pricing", list: "/settings/delivery-rules", meta: "/settings/delivery-rules/meta", detail: (id) => `/settings/delivery-rules/${id}`, update: (id) => `/settings/delivery-rules/${id}` },
  fallbackRules: { label: "Fallback rules", list: "/settings/fallback-rules", meta: "/settings/fallback-rules/meta", detail: (id) => `/settings/fallback-rules/${id}`, create: "/settings/fallback-rules", update: (id) => `/settings/fallback-rules/${id}` },
  sameDayPolicies: { label: "Same-day policy", list: "/settings/same-day-policies", meta: "/settings/same-day-policies/meta", detail: (id) => `/settings/same-day-policies/${id}`, update: (id) => `/settings/same-day-policies/${id}` },
  integrations: { label: "Integrations", list: "/settings/integrations", meta: "/settings/integrations/meta", detail: (id) => `/settings/integrations/${id}`, create: "/settings/integrations", update: (id) => `/settings/integrations/${id}` },
};

const rowId = (row: Record<string, unknown>) => String(row.id || row.provider_code || row.code || row.rule_id || row.integration_id || "");

const sectionAccess: Record<SettingsSection, string[]> = {
  providers: ["admin.settings", "settings.providers.read"],
  deliveryRules: ["admin.settings", "settings.delivery_rules.read"],
  fallbackRules: ["admin.settings", "settings.fallback_rules.read"],
  sameDayPolicies: ["admin.settings", "settings.same_day_policies.read"],
  integrations: ["admin.settings", "settings.integrations.read"],
};

export const SettingsPage = () => {
  const { user } = useAuth();
  const [section, setSection] = useState<SettingsSection>("providers");
  const [search, setSearch] = useState("");
  const [activeId, setActiveId] = useState<string | null>(null);
  const config = sections[section];
  const queryClient = useQueryClient();
  const canAccessSection = (key: SettingsSection) => isHeadOps(user) || sectionAccess[key].some((permission) => hasPermission(user, permission));
  const visibleSections = (Object.keys(sections) as SettingsSection[]).filter(canAccessSection);
  const effectiveSection = canAccessSection(section) ? section : visibleSections[0];
  const effectiveConfig = effectiveSection ? sections[effectiveSection] : config;
  const listQuery = useQuery({ queryKey: ["settings", section, "list"], queryFn: () => api<ListResponse>(config.list) });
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
      <section className="settings-layout">
        <aside className="settings-section-rail">
          {visibleSections.map((key) => (
            <button key={key} className={`queue-pill ${section === key ? "active" : ""}`} type="button" onClick={() => { setSection(key); setActiveId(null); }}>
              <span>{sections[key].label}</span>
            </button>
          ))}
        </aside>
        <div className="queue-main">
          <form className="settings-search" onSubmit={(event) => event.preventDefault()}>
            <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder={`Search ${config.label.toLowerCase()}`} />
            {config.create ? <button className="dub-button secondary" type="button" onClick={() => setActiveId("__new__")}>New</button> : null}
          </form>
          {listQuery.isLoading ? <LoadingState label={`Loading ${config.label}`} /> : null}
          {listQuery.isError ? <ErrorState message={listQuery.error.message} onRetry={() => void listQuery.refetch()} /> : null}
          {listQuery.data ? (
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
        </div>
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
        />
      ) : null}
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
          <button className="dub-button primary" type="submit" disabled={saving || (!detail && !canCreate)}>Save</button>
          {detail ? <button className="dub-button secondary" type="button" disabled={saving} onClick={onSubmit}>Submit</button> : null}
          {detail ? <button className="dub-button secondary" type="button" disabled={saving} onClick={onApprove}>Approve</button> : null}
          {detail ? <button className="dub-button secondary" type="button" disabled={saving} onClick={onReject}>Reject</button> : null}
        </div>
      </form>
      {onUpload ? (
        <form className="settings-form" onSubmit={(event) => {
          event.preventDefault();
          const formData = new FormData(event.currentTarget);
          onUpload(formData);
          event.currentTarget.reset();
        }}>
          <label className="settings-form-span">Provider contract<input name="document_file" type="file" required /></label>
          <label className="settings-form-span">Upload note<textarea name="note" rows={3} /></label>
          <button className="dub-button secondary" type="submit" disabled={saving}>Upload contract</button>
        </form>
      ) : null}
    </aside>
  );
};
