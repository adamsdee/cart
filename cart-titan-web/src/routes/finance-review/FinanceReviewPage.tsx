import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { api, postJson } from "../../shared/api/client";
import { dateTime, money, titleCase } from "../../shared/formatting/format";
import { DataTable } from "../../shared/ui/DataTable";
import { PageHeader } from "../../shared/ui/PageHeader";
import { ErrorState, LoadingState } from "../../shared/ui/StateViews";
import { OperationalQueueRoute } from "../orders/OperationalQueueRoute";

type SettlementBatch = {
  id: string;
  provider_code: string;
  settlement_reference: string;
  settlement_date?: string | null;
  gross_amount: string;
  fee_amount: string;
  net_amount: string;
  currency: string;
  matched_count: number;
  open_exception_count: number;
  transaction_count: number;
  status: string;
  posted_at?: string | null;
  odoo_move_id?: number | null;
  odoo_move_name?: string | null;
};

type SettlementException = {
  id: string;
  exception_code: string;
  severity: string;
  status: string;
  summary: string;
  required_action?: string | null;
  created_at?: string | null;
  resolved_at?: string | null;
  resolved_by?: string | null;
  resolution_action?: string | null;
};

type SettlementTransaction = {
  id: string;
  transaction_reference: string;
  status: string;
  gross_amount: string;
  fee_amount: string;
  net_amount: string;
  settled_at?: string | null;
  match?: {
    auto_accepted?: boolean;
    match_reason?: string | null;
    blocking_reasons?: string[];
  } | null;
  exceptions?: SettlementException[];
};

type SettlementListResponse = {
  items: SettlementBatch[];
  total: number;
  limit: number;
  offset: number;
  summary?: Record<string, number>;
};

type SettlementDetail = SettlementBatch & {
  transactions: SettlementTransaction[];
};

const statusOptions = ["action_needed", "ready_to_post", "review_required", "matching", "posted"];

const resolutionActions = [
  { value: "confirm_correct_match", label: "Confirm match" },
  { value: "attach_missing_payment", label: "Attach missing payment" },
  { value: "mark_external", label: "Mark external" },
  { value: "mark_refunded_reversed", label: "Mark refunded/reversed" },
  { value: "escalate", label: "Escalate" },
];

export const FinanceReviewPage = () => {
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") || "orders";

  if (tab === "settlements") {
    return <SettlementReviewPage onShowOrders={() => setParams(new URLSearchParams())} />;
  }

  return (
    <div className="finance-review-shell">
      <div className="finance-review-tabs">
        <button className="dub-button dub-button-primary" type="button">Order finance queue</button>
        <button className="dub-button dub-button-outline" type="button" onClick={() => setParams(new URLSearchParams({ tab: "settlements" }))}>Settlement batches</button>
      </div>
      <OperationalQueueRoute kind="finance" />
    </div>
  );
};

const SettlementReviewPage = ({ onShowOrders }: { onShowOrders: () => void }) => {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState("action_needed");
  const [selected, setSelected] = useState<SettlementBatch | null>(null);
  const [postingMessage, setPostingMessage] = useState("");

  const listQuery = useQuery({
    queryKey: ["finance-settlements", status],
    queryFn: () => api<SettlementListResponse>(`/finance/settlements?limit=100${status ? `&status=${encodeURIComponent(status)}` : ""}`),
  });
  const activeBatch = selected || listQuery.data?.items[0] || null;
  const detailQuery = useQuery({
    queryKey: ["finance-settlement-detail", activeBatch?.provider_code, activeBatch?.settlement_reference],
    queryFn: () => api<SettlementDetail>(`/finance/settlements/${activeBatch?.provider_code}/${encodeURIComponent(activeBatch?.settlement_reference || "")}`),
    enabled: Boolean(activeBatch),
  });
  const postMutation = useMutation({
    mutationFn: () => postJson<Record<string, unknown>>(`/finance/settlements/${activeBatch?.provider_code}/${encodeURIComponent(activeBatch?.settlement_reference || "")}/post-to-odoo`, { closure_note: "Posted from Cart Titan finance review" }),
    onSuccess: (payload) => {
      setPostingMessage(`Posted to Odoo${payload.odoo_move_name ? ` as ${String(payload.odoo_move_name)}` : ""}.`);
      queryClient.invalidateQueries({ queryKey: ["finance-settlements"] });
      queryClient.invalidateQueries({ queryKey: ["finance-settlement-detail"] });
    },
    onError: (error) => setPostingMessage(error instanceof Error ? error.message : "Posting failed"),
  });
  const summary = listQuery.data?.summary || {};
  const detail = detailQuery.data;
  const exceptions = useMemo(
    () =>
      detail?.transactions.flatMap((transaction) =>
        (transaction.exceptions || []).map((exception) => ({ ...exception, transaction_reference: transaction.transaction_reference })),
      ) || [],
    [detail],
  );

  return (
    <div className="route-stack finance-settlements-page" data-route="settlement-batches">
      <PageHeader
        kicker="Finance review"
        title="Settlement batches"
        copy="Review provider settlements from Ymir, clear exceptions, then post one controlled settlement journal entry to Odoo."
        actions={
          <div className="finance-review-tabs">
            <button className="dub-button dub-button-outline" type="button" onClick={onShowOrders}>Order finance queue</button>
            <button className="dub-button dub-button-primary" type="button">Settlement batches</button>
          </div>
        }
      />
      <div className="settlement-status-strip">
        <button className={`queue-pill ${status === "" ? "active" : ""}`} type="button" onClick={() => setStatus("")}><span>All</span><strong>{listQuery.data?.total || 0}</strong></button>
        {statusOptions.map((option) => (
          <button key={option} className={`queue-pill ${status === option ? "active" : ""}`} type="button" onClick={() => setStatus(option)}><span>{titleCase(option)}</span><strong>{summary[option] || 0}</strong></button>
        ))}
      </div>
      {listQuery.isLoading ? <LoadingState label="Loading settlements" /> : null}
      {listQuery.isError ? <ErrorState message={listQuery.error.message} onRetry={() => void listQuery.refetch()} /> : null}
      {listQuery.data ? (
        <div className="settlement-layout">
          <DataTable
            rows={listQuery.data.items}
            emptyTitle="No settlement batches in this state"
            onRowClick={(row) => {
              setPostingMessage("");
              setSelected(row);
            }}
            columns={[
              { key: "reference", header: "Batch", render: (row) => <><strong>{row.settlement_reference}</strong><span>{row.provider_code.toUpperCase()} · {row.settlement_date || "-"}</span></> },
              { key: "status", header: "Status", render: (row) => <span className={`status-chip settlement-status-${row.status}`}>{titleCase(row.status)}</span> },
              { key: "net", header: "Net", render: (row) => money(row.net_amount) },
              { key: "fees", header: "Fees", render: (row) => money(row.fee_amount) },
              { key: "match", header: "Match", render: (row) => `${row.matched_count.toLocaleString("en-NG")} / ${row.transaction_count.toLocaleString("en-NG")}` },
              { key: "exceptions", header: "Open exceptions", render: (row) => row.open_exception_count.toLocaleString("en-NG") },
              { key: "posted", header: "Odoo", render: (row) => row.odoo_move_name || (row.posted_at ? `Posted ${dateTime(row.posted_at)}` : "-") },
            ]}
          />
          <aside className="dub-card settlement-detail-pane">
            {!activeBatch ? <p className="dub-card-note">Select a settlement batch to review.</p> : null}
            {detailQuery.isLoading && activeBatch ? <LoadingState label="Loading batch detail" /> : null}
            {detailQuery.isError ? <ErrorState message={detailQuery.error.message} onRetry={() => void detailQuery.refetch()} /> : null}
            {detail ? (
              <>
                <div className="dub-card-head"><div><p className="dub-card-label">{detail.provider_code.toUpperCase()}</p><h2 className="dub-heading-sm">{detail.settlement_reference}</h2></div><span className={`status-chip settlement-status-${detail.status}`}>{titleCase(detail.status)}</span></div>
                <div className="settlement-metrics"><Metric label="Gross" value={money(detail.gross_amount)} /><Metric label="Fees" value={money(detail.fee_amount)} /><Metric label="Net" value={money(detail.net_amount)} /><Metric label="Open exceptions" value={detail.open_exception_count.toLocaleString("en-NG")} /></div>
                <button className="dub-button dub-button-primary" type="button" disabled={detail.status !== "ready_to_post" || postMutation.isPending} onClick={() => postMutation.mutate()}>{postMutation.isPending ? "Posting..." : "Post to Odoo"}</button>
                {detail.status !== "ready_to_post" ? <p className="dub-card-note">Posting unlocks only when Ymir says every transaction is acceptable.</p> : null}
                {postingMessage ? <p className="settlement-message">{postingMessage}</p> : null}
                <h3 className="settlement-section-title">Exceptions</h3>
                {exceptions.length ? <ExceptionList exceptions={exceptions} provider={detail.provider_code} settlementRef={detail.settlement_reference} /> : <p className="dub-card-note">No exceptions on this batch.</p>}
                <h3 className="settlement-section-title">Transactions</h3>
                <div className="settlement-transaction-list">
                  {detail.transactions.slice(0, 30).map((transaction) => <div key={transaction.id} className="settlement-transaction-row"><div><strong>{transaction.transaction_reference}</strong><span>{titleCase(transaction.status)} · {dateTime(transaction.settled_at)}</span></div><div>{money(transaction.net_amount)}</div></div>)}
                </div>
              </>
            ) : null}
          </aside>
        </div>
      ) : null}
    </div>
  );
};

const Metric = ({ label, value }: { label: string; value: string }) => <div><span>{label}</span><strong>{value}</strong></div>;

const ExceptionList = ({ exceptions, provider, settlementRef }: { exceptions: Array<SettlementException & { transaction_reference: string }>; provider: string; settlementRef: string }) => {
  const queryClient = useQueryClient();
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [actions, setActions] = useState<Record<string, string>>({});
  const mutation = useMutation({
    mutationFn: ({ id, action, note }: { id: string; action: string; note: string }) => postJson(`/finance/settlement-exceptions/${id}/resolve`, { action, note }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["finance-settlements"] });
      queryClient.invalidateQueries({ queryKey: ["finance-settlement-detail", provider, settlementRef] });
    },
  });
  return (
    <div className="settlement-exception-list">
      {exceptions.map((exception) => {
        const action = actions[exception.id] || "confirm_correct_match";
        const note = notes[exception.id] || "";
        const isOpen = exception.status === "open";
        return (
          <div key={exception.id} className="settlement-exception-row">
            <div><strong>{exception.summary}</strong><span>{exception.transaction_reference} · {exception.exception_code} · {titleCase(exception.severity)}</span>{exception.required_action ? <p>{exception.required_action}</p> : null}</div>
            {isOpen ? (
              <form onSubmit={(event) => { event.preventDefault(); mutation.mutate({ id: exception.id, action, note }); }}>
                <select value={action} onChange={(event) => setActions((current) => ({ ...current, [exception.id]: event.target.value }))}>{resolutionActions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select>
                <input value={note} minLength={3} placeholder="Resolution note" onChange={(event) => setNotes((current) => ({ ...current, [exception.id]: event.target.value }))} />
                <button className="dub-button dub-button-outline compact-btn" type="submit" disabled={mutation.isPending || note.trim().length < 3}>Resolve</button>
              </form>
            ) : <span className="status-chip">Resolved: {titleCase(exception.resolution_action || "done")}</span>}
          </div>
        );
      })}
    </div>
  );
};
