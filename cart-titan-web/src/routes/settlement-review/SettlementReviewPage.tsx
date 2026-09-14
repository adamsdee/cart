import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, BarChart3, CheckCircle2, Clock3, FileText, Search, WalletCards, X } from "lucide-react";
import { api, postJson } from "../../shared/api/client";
import type { SettlementReviewBatch, SettlementReviewDetail, SettlementReviewException, SettlementReviewListResponse, SettlementReviewStatus, SettlementReviewTransaction } from "../../shared/api/types";
import { dateTime, money, titleCase } from "../../shared/formatting/format";
import { PageHeader } from "../../shared/ui/PageHeader";
import { ErrorState, LoadingState } from "../../shared/ui/StateViews";

const statusTabs: Array<{ key: "all" | SettlementReviewStatus; label: string }> = [
  { key: "all", label: "All settlements" },
  { key: "ready_for_odoo", label: "Ready for Odoo" },
  { key: "in_review", label: "In review" },
  { key: "posted", label: "Posted" },
  { key: "action_needed", label: "Action needed" },
];

const resolutionActions = [
  { key: "confirm_correct_match", label: "Confirm correct match", copy: "Link this transaction to an existing order/payment." },
  { key: "attach_missing_payment", label: "Attach missing payment", copy: "Create and link a payment verification record." },
  { key: "mark_refunded_reversed", label: "Mark as refunded / reversed", copy: "This payment was refunded or reversed." },
  { key: "mark_external", label: "Mark as external", copy: "POS, manual, or other non-Woo transaction." },
  { key: "escalate", label: "Escalate", copy: "Send to Finance/Ops for deeper review." },
] as const;

const providerLabel = (code: string | null | undefined) => {
  const normalized = String(code || "").toLowerCase();
  if (normalized === "opay") return "OPay";
  if (normalized === "seerbit") return "SeerBit";
  if (normalized === "paystack") return "Paystack";
  return titleCase(normalized || "provider");
};

const statusLabel = (status: string | null | undefined) => {
  if (status === "ready_for_odoo") return "Ready for Odoo";
  if (status === "action_needed") return "Not ready for Odoo";
  if (status === "posted") return "Posted to Odoo";
  if (status === "in_review") return "In review";
  return titleCase(status || "review");
};

const batchStatusClass = (status: string | null | undefined) => {
  if (status === "ready_for_odoo") return "is-green";
  if (status === "posted") return "is-purple";
  if (status === "action_needed") return "is-amber";
  return "is-blue";
};

const ProviderMark = ({ code }: { code: string }) => (
  <span className={`settlement-provider settlement-provider-${String(code || "provider").toLowerCase()}`}>
    <i>{providerLabel(code).slice(0, 2)}</i>
    {providerLabel(code)}
  </span>
);

const useSettlementList = (provider: string, statusFilter: string, search: string) =>
  useQuery({
    queryKey: ["settlement-review", provider, statusFilter, search],
    queryFn: () => {
      const params = new URLSearchParams();
      if (provider !== "all") params.set("provider", provider);
      if (statusFilter !== "all") params.set("status", statusFilter);
      if (search.trim()) params.set("search", search.trim());
      const query = params.toString();
      return api<SettlementReviewListResponse>(`/settlements${query ? `?${query}` : ""}`);
    },
  });

const useSettlementDetail = (selected: SettlementReviewBatch | null) =>
  useQuery({
    queryKey: ["settlement-review-detail", selected?.provider_code, selected?.settlement_reference],
    queryFn: () => api<SettlementReviewDetail>(`/settlements/${selected?.provider_code}/${selected?.settlement_reference}`),
    enabled: Boolean(selected),
  });

const kpiValue = (items: SettlementReviewBatch[], predicate: (item: SettlementReviewBatch) => boolean) => items.filter(predicate).length;

const exceptionCopy = (exception: SettlementReviewException, transaction: SettlementReviewTransaction) => {
  const context = exception.raw_context || {};
  const commerce = typeof context.commerce_context === "object" && context.commerce_context ? (context.commerce_context as Record<string, unknown>) : {};
  const wooOrder = commerce.woo_order_id ? `Woo order ${commerce.woo_order_id}` : "Woo order";
  const wooStatus = commerce.woo_status ? String(commerce.woo_status) : null;
  if (wooStatus === "cancelled") return `${wooOrder} is cancelled, but provider settlement includes payment ${transaction.transaction_reference}. Confirm refund, reversal, or correct payment record.`;
  return exception.required_action || exception.summary;
};

const auditEvents = (detail: SettlementReviewDetail) => {
  const exceptionEvents = detail.transactions.flatMap((transaction) =>
    (transaction.exceptions || []).flatMap((exception) => {
      const events = [];
      if (exception.created_at) {
        events.push({
          at: exception.created_at,
          title: "Exception opened",
          copy: `${transaction.transaction_reference}: ${exception.summary}`,
        });
      }
      if (exception.resolved_at) {
        events.push({
          at: exception.resolved_at,
          title: "Exception resolved",
          copy: `${exception.resolution_action ? titleCase(exception.resolution_action) : "Resolved"} by ${exception.resolved_by || "Finance"}`,
        });
      }
      return events;
    }),
  );
  return [
    ...exceptionEvents,
    ...(detail.closed_at ? [{ at: detail.closed_at, title: "Settlement closed", copy: `Closed by ${detail.closed_by || "Finance"}` }] : []),
    ...(detail.posted_at ? [{ at: detail.posted_at, title: "Posted to Odoo", copy: detail.odoo_move_name || "Odoo move created" }] : []),
  ].sort((a, b) => new Date(b.at).getTime() - new Date(a.at).getTime());
};

export const SettlementReviewPage = () => {
  const queryClient = useQueryClient();
  const [provider, setProvider] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<SettlementReviewBatch | null>(null);
  const [transactionFilter, setTransactionFilter] = useState<"all" | "matched" | "exception">("all");
  const [reviewTransaction, setReviewTransaction] = useState<SettlementReviewTransaction | null>(null);
  const [selectedResolutionAction, setSelectedResolutionAction] = useState<(typeof resolutionActions)[number]["key"] | "">("");
  const [resolutionNote, setResolutionNote] = useState("");
  const [reportsOpen, setReportsOpen] = useState(false);
  const listQuery = useSettlementList(provider, statusFilter, search);
  const detailQuery = useSettlementDetail(selected);
  const resolveMutation = useMutation({
    mutationFn: ({ exceptionId, action, note }: { exceptionId: string; action: string; note: string }) =>
      postJson(`/settlements/exceptions/${exceptionId}/resolve`, { action, note }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["settlement-review"] }),
        queryClient.invalidateQueries({ queryKey: ["settlement-review-detail"] }),
      ]);
      setReviewTransaction(null);
    },
  });
  const postToOdooMutation = useMutation({
    mutationFn: ({ providerCode, settlementReference }: { providerCode: string; settlementReference: string }) =>
      postJson(`/settlements/${providerCode}/${settlementReference}/post-to-odoo`, { closure_note: "Closed from Cart Titan Settlement Review." }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["settlement-review"] }),
        queryClient.invalidateQueries({ queryKey: ["settlement-review-detail"] }),
      ]);
    },
  });

  useEffect(() => {
    setSelectedResolutionAction("");
    setResolutionNote("");
    resolveMutation.reset();
  }, [reviewTransaction?.id]);

  const items = listQuery.data?.items || [];
  const providers = useMemo(() => Array.from(new Set(items.map((item) => item.provider_code))).filter(Boolean), [items]);
  const totalSettled = items.reduce((sum, item) => sum + Number(item.net_amount || 0), 0);
  const detail = detailQuery.data;
  const transactions = detail?.transactions || [];
  const filteredTransactions = transactions.filter((transaction) => transactionFilter === "all" || transaction.status === transactionFilter);
  const exceptionCount = transactions.filter((transaction) => transaction.status === "exception").length;
  const firstException = reviewTransaction?.exceptions?.[0];

  if (listQuery.isLoading) return <div className="route-stack settlement-review-workspace"><LoadingState /></div>;
  if (listQuery.isError) return <div className="route-stack settlement-review-workspace"><ErrorState message="Cart Titan could not load settlement data from Ymir." /></div>;

  return (
    <div className="route-stack settlement-review-workspace" data-route="settlement-review">
      <PageHeader
        kicker="Finance"
        title="Settlement Review"
        copy="Review provider settlements, resolve exceptions, and post clean payouts to Odoo."
        actions={<button className="dub-button dub-button-outline" type="button" onClick={() => setReportsOpen(true)}><BarChart3 size={15} /> View reports</button>}
      />

      <section className="settlement-kpis" aria-label="Settlement summary">
        <div className="settlement-kpi"><FileText size={20} /><div><strong>{listQuery.data?.total || items.length}</strong><span>Total settlements</span></div></div>
        <div className="settlement-kpi is-green"><CheckCircle2 size={20} /><div><strong>{kpiValue(items, (item) => item.status === "ready_for_odoo")}</strong><span>Ready for Odoo</span></div></div>
        <div className="settlement-kpi is-amber"><Clock3 size={20} /><div><strong>{kpiValue(items, (item) => item.status === "in_review")}</strong><span>In review</span></div></div>
        <div className="settlement-kpi is-red"><AlertTriangle size={20} /><div><strong>{kpiValue(items, (item) => item.open_exception_count > 0)}</strong><span>Action needed</span></div></div>
        <div className="settlement-kpi"><WalletCards size={20} /><div><strong>{money(totalSettled)}</strong><span>Total settled in view</span></div></div>
      </section>

      <section className="dub-card table-card settlement-panel">
        <div className="settlement-panel-toolbar">
          <div className="settlement-tabs" role="tablist" aria-label="Settlement status">
            {statusTabs.map((tab) => (
              <button key={tab.key} className={statusFilter === tab.key ? "active" : ""} type="button" onClick={() => setStatusFilter(tab.key)}>
                {tab.label}
              </button>
            ))}
          </div>
          <div className="settlement-filters">
            <select value={provider} onChange={(event) => setProvider(event.target.value)} aria-label="Provider filter">
              <option value="all">Provider: All</option>
              {providers.map((code) => <option key={code} value={code}>{providerLabel(code)}</option>)}
            </select>
            <label className="settlement-search">
              <Search size={14} />
              <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search settlements..." />
            </label>
          </div>
        </div>

        <div className="dub-table-wrap settlement-table-wrap">
          <table className="dub-table settlement-table">
            <thead>
              <tr>
                <th>Settlement ID</th>
                <th>Provider</th>
                <th>Payout date</th>
                <th>Gross amount</th>
                <th>Fees</th>
                <th>Expected bank</th>
                <th>Matched</th>
                <th>Exceptions</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={`${item.provider_code}-${item.settlement_reference}`}>
                  <td><strong>{item.settlement_reference}</strong></td>
                  <td><ProviderMark code={item.provider_code} /></td>
                  <td>{item.settlement_date ? dateTime(item.settlement_date) : "-"}</td>
                  <td>{money(item.gross_amount)}</td>
                  <td>{money(item.fee_amount)}</td>
                  <td><strong>{money(item.net_amount)}</strong></td>
                  <td className="settlement-good">{item.matched_count}</td>
                  <td className={item.open_exception_count ? "settlement-bad" : "settlement-good"}>{item.open_exception_count}</td>
                  <td><span className={`settlement-status ${batchStatusClass(item.status)}`}>{statusLabel(item.status)}</span></td>
                  <td>
                    <button
                      className="dub-button dub-button-outline settlement-row-action"
                      type="button"
                      aria-label={`Review settlement ${item.settlement_reference}`}
                      onClick={() => {
                        setSelected(item);
                        setTransactionFilter("all");
                      }}
                    >
                      Review
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!items.length ? <div className="settlement-empty"><strong>No settlements in this view</strong><span>Change the filters or search another payout reference.</span></div> : null}
        </div>
      </section>

      {selected ? (
        <aside className="settlement-detail" aria-label="Settlement details">
          <button className="settlement-detail-close" type="button" onClick={() => { setSelected(null); setReviewTransaction(null); }} aria-label="Close settlement detail"><X size={18} /></button>
          {detailQuery.isLoading ? <LoadingState /> : detailQuery.isError || !detail ? (
            <ErrorState message="Cart Titan could not load this payout detail from Ymir." />
          ) : (
            <>
              <div className="settlement-detail-head">
                <ProviderMark code={detail.provider_code} />
                <h2>{providerLabel(detail.provider_code)} settlement {detail.settlement_reference}</h2>
                <span className={`settlement-status ${batchStatusClass(detail.status)}`}>{statusLabel(detail.status)}</span>
                <p>Payout date: {detail.settlement_date ? dateTime(detail.settlement_date) : "-"} · Reference: {detail.settlement_reference}</p>
              </div>
              <div className="settlement-detail-grid">
                <div><strong>{money(detail.gross_amount)}</strong><span>Gross amount</span></div>
                <div><strong>{money(detail.fee_amount)}</strong><span>Fees</span></div>
                <div><strong>{money(detail.net_amount)}</strong><span>Expected bank</span></div>
                <div><strong>{detail.matched_count}</strong><span>Matched</span></div>
                <div><strong className={detail.open_exception_count ? "settlement-bad" : ""}>{detail.open_exception_count}</strong><span>Need review</span></div>
              </div>
              <div className="settlement-detail-actions">
                <button
                  className="dub-button dub-button-primary"
                  type="button"
                  disabled={detail.open_exception_count > 0 || postToOdooMutation.isPending}
                  onClick={() => postToOdooMutation.mutate({ providerCode: detail.provider_code, settlementReference: detail.settlement_reference })}
                >
                  {postToOdooMutation.isPending ? "Posting..." : detail.open_exception_count > 0 ? "Resolve exceptions before Odoo" : "Re-check & Post to Odoo"}
                </button>
              </div>
              {postToOdooMutation.isError ? <p className="form-error">Ymir did not post this settlement. Re-check exceptions and posting configuration.</p> : null}
              <div className="settlement-tabs settlement-transaction-tabs" role="tablist" aria-label="Settlement transactions">
                <button className={transactionFilter === "all" ? "active" : ""} type="button" onClick={() => setTransactionFilter("all")}>All transactions ({transactions.length})</button>
                <button className={transactionFilter === "matched" ? "active" : ""} type="button" onClick={() => setTransactionFilter("matched")}>Matched ({transactions.filter((transaction) => transaction.status === "matched").length})</button>
                <button className={transactionFilter === "exception" ? "active" : ""} type="button" onClick={() => setTransactionFilter("exception")}>Exceptions ({exceptionCount})</button>
              </div>
              <div className="settlement-transactions">
                {filteredTransactions.map((transaction) => (
                  <article key={transaction.id} className={`settlement-transaction ${transaction.status === "exception" ? "has-exception" : ""}`}>
                    <div>
                      <span>{transaction.settled_at ? dateTime(transaction.settled_at) : "Settlement transaction"}</span>
                      <strong>{transaction.transaction_reference}</strong>
                      <small>{transaction.alternate_references?.join(", ") || "No alternate reference"}</small>
                    </div>
                    <div><span>Amount</span><strong>{money(transaction.gross_amount)}</strong><small>Fee {money(transaction.fee_amount)}</small></div>
                    <div><span>Match</span><strong>{titleCase(transaction.status)}</strong><small>{transaction.match?.match_reason || transaction.exceptions?.[0]?.summary || "No issue"}</small></div>
                    <button
                      className="dub-button dub-button-outline"
                      type="button"
                      aria-label={`${transaction.status === "exception" ? "Review exception for" : "View transaction"} ${transaction.transaction_reference}`}
                      onClick={() => setReviewTransaction(transaction)}
                    >
                      {transaction.status === "exception" ? "Review" : "View"}
                    </button>
                  </article>
                ))}
              </div>
              <section className="settlement-audit-card">
                <h3>Audit history</h3>
                {auditEvents(detail).length ? (
                  <div className="settlement-audit-list">
                    {auditEvents(detail).map((event) => (
                      <article key={`${event.at}-${event.title}-${event.copy}`}>
                        <time>{dateTime(event.at)}</time>
                        <div><strong>{event.title}</strong><span>{event.copy}</span></div>
                      </article>
                    ))}
                  </div>
                ) : (
                  <p>No settlement audit events yet.</p>
                )}
              </section>
            </>
          )}
        </aside>
      ) : null}

      {reportsOpen ? (
        <div className="settlement-modal-backdrop" role="presentation">
          <section className="settlement-review-drawer" role="dialog" aria-modal="true" aria-label="Settlement reports">
            <button className="settlement-detail-close" type="button" onClick={() => setReportsOpen(false)} aria-label="Close settlement reports"><X size={18} /></button>
            <span className="dub-feature-pill dub-pill-orange">Reports</span>
            <h2>Settlement reports</h2>
            <p className="settlement-report-copy">This report summarizes the settlements currently loaded from Ymir. Change filters on the main page to change the reporting view.</p>
            <div className="settlement-report-grid">
              <div><strong>{items.length}</strong><span>Settlements in view</span></div>
              <div><strong>{items.reduce((sum, item) => sum + item.transaction_count, 0)}</strong><span>Transactions</span></div>
              <div><strong>{items.reduce((sum, item) => sum + item.open_exception_count, 0)}</strong><span>Open exceptions</span></div>
              <div><strong>{money(totalSettled)}</strong><span>Expected bank</span></div>
            </div>
            <table className="settlement-report-table">
              <thead><tr><th>Provider</th><th>Settlements</th><th>Ready</th><th>Action needed</th><th>Expected bank</th></tr></thead>
              <tbody>
                {Array.from(new Set(items.map((item) => item.provider_code))).map((code) => {
                  const providerItems = items.filter((item) => item.provider_code === code);
                  return (
                    <tr key={code}>
                      <td><ProviderMark code={code} /></td>
                      <td>{providerItems.length}</td>
                      <td>{providerItems.filter((item) => item.status === "ready_for_odoo").length}</td>
                      <td>{providerItems.reduce((sum, item) => sum + item.open_exception_count, 0)}</td>
                      <td>{money(providerItems.reduce((sum, item) => sum + Number(item.net_amount || 0), 0))}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>
        </div>
      ) : null}

      {reviewTransaction ? (
        <div className="settlement-modal-backdrop" role="presentation">
          <section className="settlement-review-drawer" role="dialog" aria-modal="true" aria-label="Review settlement exception">
            <button className="settlement-detail-close" type="button" onClick={() => setReviewTransaction(null)} aria-label="Close exception review"><X size={18} /></button>
            <span className="dub-feature-pill dub-pill-orange">Review exception</span>
            <h2>{reviewTransaction.transaction_reference}</h2>
            <div className="settlement-exception-summary">
              <div><span>Reference</span><strong>{reviewTransaction.transaction_reference}</strong></div>
              <div><span>Amount</span><strong>{money(reviewTransaction.gross_amount)}</strong></div>
              <div><span>Provider</span><ProviderMark code={reviewTransaction.provider_code || selected?.provider_code || "provider"} /></div>
            </div>
            {firstException ? <p className="settlement-warning">{exceptionCopy(firstException, reviewTransaction)}</p> : <p className="settlement-ok">This transaction has no open exception.</p>}
            <h3>Choose an action</h3>
            <div className="settlement-resolution-grid">
              {resolutionActions.map((action) => (
                <button
                  key={action.key}
                  className={selectedResolutionAction === action.key ? "active" : ""}
                  type="button"
                  disabled={!firstException || resolveMutation.isPending}
                  onClick={() => setSelectedResolutionAction(action.key)}
                >
                  <strong>{action.label}</strong>
                  <span>{action.copy}</span>
                </button>
              ))}
            </div>
            <label className="settlement-note">
              Add a note
              <textarea
                value={resolutionNote}
                onChange={(event) => setResolutionNote(event.target.value)}
                placeholder="Explain your decision or add context..."
                disabled={!firstException || resolveMutation.isPending}
              />
            </label>
            {resolveMutation.isError ? <p className="form-error">Could not save this settlement decision. Try again or escalate.</p> : null}
            <div className="settlement-detail-actions">
              <button className="dub-button dub-button-outline" type="button" onClick={() => setReviewTransaction(null)}>Cancel</button>
              <button
                className="dub-button dub-button-primary"
                type="button"
                disabled={!firstException || !selectedResolutionAction || resolutionNote.trim().length < 3 || resolveMutation.isPending}
                onClick={() => {
                  if (!firstException || !selectedResolutionAction) return;
                  resolveMutation.mutate({ exceptionId: firstException.id, action: selectedResolutionAction, note: resolutionNote.trim() });
                }}
              >
                {resolveMutation.isPending ? "Saving..." : "Save and resolve"}
              </button>
            </div>
          </section>
        </div>
      ) : null}
    </div>
  );
};
