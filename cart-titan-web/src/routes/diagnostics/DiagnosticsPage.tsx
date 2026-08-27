import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../../shared/api/client";
import { dateTime, money, titleCase } from "../../shared/formatting/format";
import { PageHeader } from "../../shared/ui/PageHeader";
import { DataTable } from "../../shared/ui/DataTable";
import { ErrorState, LoadingState } from "../../shared/ui/StateViews";

type QuoteAudit = {
  id: string;
  store_code: string;
  delivery_area_code?: string | null;
  state_code?: string | null;
  service_level_code?: string | null;
  fulfillment_method_code?: string | null;
  mismatch_detected?: boolean;
  mismatch_fields?: string[];
  requested_at?: string;
  normalized?: { status?: string; customer_charge_amount?: string | number | null; matched_source?: string | null; reason_code?: string | null };
  legacy_shadow?: { status?: string; customer_charge_amount?: string | number | null; matched_source?: string | null; reason_code?: string | null };
  [key: string]: unknown;
};

export const DiagnosticsPage = () => {
  const [storeCode, setStoreCode] = useState("");
  const [statusCode, setStatusCode] = useState("");
  const [mismatchOnly, setMismatchOnly] = useState(false);
  const [offset, setOffset] = useState(0);
  const [activeId, setActiveId] = useState<string | null>(null);
  const limit = 25;
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (storeCode) params.set("store_code", storeCode);
  if (statusCode) params.set("status_code", statusCode);
  if (mismatchOnly) params.set("mismatch_only", "true");
  const listQuery = useQuery({ queryKey: ["diagnostics", "quote-audits", storeCode, statusCode, mismatchOnly, offset], queryFn: () => api<{ items: QuoteAudit[]; total?: number }>(`/diagnostics/quote-audits?${params.toString()}`) });
  const detailQuery = useQuery({ queryKey: ["diagnostics", "quote-audits", activeId], enabled: Boolean(activeId), queryFn: () => api<QuoteAudit>(`/diagnostics/quote-audits/${activeId}`) });

  return (
    <div className={`route-stack ${activeId ? "has-route-drawer" : ""}`} data-route="diagnostics">
      <PageHeader kicker="Diagnostics" title="Quote and integration audits" copy="Technical visibility into checkout quote decisions and Woo/Cart Titan parity risks." />
      <section className="dub-card diagnostics-filter-row">
        <label>Store<input value={storeCode} onChange={(event) => { setStoreCode(event.target.value); setOffset(0); }} placeholder="trr / uby" /></label>
        <label>Status<input value={statusCode} onChange={(event) => { setStatusCode(event.target.value); setOffset(0); }} placeholder="quoted / fallback" /></label>
        <label className="settings-checkbox-row"><input type="checkbox" checked={mismatchOnly} onChange={(event) => { setMismatchOnly(event.target.checked); setOffset(0); }} /> Mismatch only</label>
      </section>
      {listQuery.isLoading ? <LoadingState label="Loading diagnostics" /> : null}
      {listQuery.isError ? <ErrorState message={listQuery.error.message} onRetry={() => void listQuery.refetch()} /> : null}
      {listQuery.data ? (
        <>
          <DataTable
            rows={listQuery.data.items}
            columns={[
              { key: "store", header: "Store", render: (row) => String(row.store_code || "").toUpperCase() },
              { key: "area", header: "Area", render: (row) => row.delivery_area_code || "-" },
              { key: "service", header: "Service", render: (row) => titleCase(row.service_level_code || row.fulfillment_method_code) },
              { key: "status", header: "Decision", render: (row) => <span className="status-chip">{row.mismatch_detected ? "Mismatch" : "Aligned"}</span> },
              { key: "time", header: "Requested", render: (row) => dateTime(row.requested_at) },
            ]}
            emptyTitle="No quote audits match these filters"
            onRowClick={(row) => setActiveId(row.id)}
          />
          <div className="pagination-row">
            <span>{listQuery.data.total ?? listQuery.data.items.length} total</span>
            <div className="action-row">
              <button className="dub-button dub-button-outline" disabled={offset <= 0} onClick={() => setOffset(Math.max(0, offset - limit))}>Previous</button>
              <button className="dub-button dub-button-outline" disabled={listQuery.data.items.length < limit} onClick={() => setOffset(offset + limit)}>Next</button>
            </div>
          </div>
        </>
      ) : null}
      {activeId ? (
        <aside className="drawer settings-drawer">
          <div className="dub-card-head">
            <div>
              <p className="dub-card-label">{detailQuery.data?.store_code?.toUpperCase() || "Quote audit"}</p>
              <h2 className="dub-heading-sm">{detailQuery.data?.delivery_area_code || activeId.slice(0, 8)}</h2>
            </div>
            <button className="icon-btn" type="button" onClick={() => setActiveId(null)} aria-label="Close diagnostic detail">x</button>
          </div>
          {detailQuery.isLoading ? <LoadingState label="Loading audit detail" /> : null}
          {detailQuery.isError ? <p className="form-error">{detailQuery.error.message}</p> : null}
          {detailQuery.data ? (
            <>
              <div className="detail-grid">
                <div><dt>Normalized</dt><dd>{titleCase(detailQuery.data.normalized?.status)} · {money(detailQuery.data.normalized?.customer_charge_amount)}</dd></div>
                <div><dt>Normalized source</dt><dd>{detailQuery.data.normalized?.matched_source || "-"}</dd></div>
                <div><dt>Normalized reason</dt><dd>{titleCase(detailQuery.data.normalized?.reason_code)}</dd></div>
                <div><dt>Legacy shadow</dt><dd>{titleCase(detailQuery.data.legacy_shadow?.status)} · {money(detailQuery.data.legacy_shadow?.customer_charge_amount)}</dd></div>
                <div><dt>Legacy source</dt><dd>{detailQuery.data.legacy_shadow?.matched_source || "-"}</dd></div>
                <div><dt>Legacy reason</dt><dd>{titleCase(detailQuery.data.legacy_shadow?.reason_code)}</dd></div>
                <div><dt>Mismatch fields</dt><dd>{detailQuery.data.mismatch_fields?.join(" · ") || "None"}</dd></div>
                <div><dt>Requested</dt><dd>{dateTime(detailQuery.data.requested_at)}</dd></div>
              </div>
              <section className="settings-provider-summary">
                <h3>Full audit payload</h3>
                <pre className="diagnostics-json">{JSON.stringify(detailQuery.data, null, 2)}</pre>
              </section>
            </>
          ) : null}
        </aside>
      ) : null}
    </div>
  );
};
