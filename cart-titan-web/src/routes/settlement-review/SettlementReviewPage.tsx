import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useLocation } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Clock3,
  ExternalLink,
  Search,
  X,
} from "lucide-react";
import { api, postJson } from "../../shared/api/client";
import type {
  SettlementReviewBatch,
  SettlementReviewTransaction,
} from "../../shared/api/types";
import { useAuth } from "../../shared/auth/AuthContext";
import { dateTime, titleCase } from "../../shared/formatting/format";
import {
  BlockedState,
  EmptyState,
  ErrorState,
  LoadingState,
} from "../../shared/ui/StateViews";
import "./settlement-page.css";
import { PaymentReference } from "./PaymentReference";
import { SettlementMovedToOdoo } from "./SettlementMovedToOdoo";

type Payout = SettlementReviewBatch & {
  id: string;
  merchant_account_id: string;
  account_label: string;
  bank_label?: string;
  bank_last4?: string;
  provider_status?: string;
  review_token: string;
  membership_complete: boolean;
  posting_state: string;
  blocking_reasons: string[];
  last_checked_at?: string;
  posting_requested_by?: string;
  last_posting_error?: string;
  odoo_move_id?: number;
  odoo_url?: string;
  data_error?: string;
  bank_evidence?: {
    eligible: boolean;
    reference: string;
    date: string;
    verified_by: string;
    verified_at: string;
    amount: string;
  };
};
type Payment = SettlementReviewTransaction & { matched: boolean };
type Detail = Payout & { transactions: Payment[]; first_issue?: Payment };
type Page<T> = {
  items: T[];
  total: number;
  limit: number;
  offset: number;
  summary?: Record<string, number>;
  reports?: {
    status: string;
    currency: string;
    payout_count: number;
    net_amount: string;
  }[];
};
type Candidate = {
  id: string | number;
  model: string;
  reference: string;
  references?: string[];
  amount: string;
  currency: string;
  merchant_account_id: string;
};
type BankCandidate = {
  id: number;
  reference: string;
  date: string;
  amount: string;
  bank: string;
};
type AccountCheck = {
  provider_code: string;
  merchant_account_id: string;
  label: string;
  bank_label?: string;
  bank_last4?: string;
  last_success_at?: string;
  last_status: string;
  error?: string;
};
type Drawer =
  | "payments"
  | "bank"
  | "accounts"
  | "confirm"
  | "link"
  | "reports"
  | null;

const amounts = (value: unknown, currency = "NGN") => {
  if (
    value === null ||
    value === undefined ||
    value === "" ||
    !Number.isFinite(Number(value))
  )
    return "Unavailable";
  try {
    return new Intl.NumberFormat("en-NG", {
      style: "currency",
      currency,
      currencyDisplay: "narrowSymbol",
      minimumFractionDigits: Number.isInteger(Number(value)) ? 0 : 2,
      maximumFractionDigits: 2,
    }).format(Number(value));
  } catch {
    return "Unavailable";
  }
};
const day = (value: string | null | undefined) =>
  value
    ? new Date(value).toLocaleDateString("en-NG", {
        day: "numeric",
        month: "short",
        year: "numeric",
      })
    : "Date unavailable";
const endpoint = (
  payout: Pick<
    Payout,
    "provider_code" | "settlement_reference" | "merchant_account_id"
  >,
  suffix = "",
) =>
  `/finance/settlements/${encodeURIComponent(payout.provider_code)}/${encodeURIComponent(payout.settlement_reference)}${suffix}?merchant_account_id=${encodeURIComponent(payout.merchant_account_id || "")}`;
const provider = (value: string) =>
  value === "paystack"
    ? "Paystack"
    : value === "opay"
      ? "OPay"
      : value === "seerbit"
        ? "SeerBit"
        : titleCase(value);
const reasonCopy = (reason: string) => {
  const key = reason.split(":")[0];
  const copy: Record<string, string> = {
    bank_receipt_unverified: "Verify the bank receipt for this payout.",
    bank_receipt_does_not_match:
      "The bank receipt no longer agrees with this payout.",
    merchant_identity_unknown:
      "The source merchant account needs verification.",
    settlement_account_mapping_unverified:
      "The bank and accounting setup needs checking by your integration administrator.",
    settlement_membership_incomplete:
      "The full payment list has not been collected yet.",
    settlement_has_no_transactions:
      "The provider payment list is not available yet.",
    provider_payout_status_unknown:
      "The provider has not supplied a verified payout status.",
    provider_payout_not_successful:
      "The provider has not confirmed a completed payout.",
    provider_payout_contract_unverified:
      "This provider's payout evidence is not ready for posting yet.",
    settlement_exception_open: "One or more payment checks need attention.",
    transaction_not_accepted: "Find and link the verified payment.",
    accepted_match_has_no_payment: "A verified payment record must be linked.",
    payment_already_allocated:
      "A linked payment is already allocated to another payout.",
    linked_payment_evidence_changed:
      "A linked payment changed and needs review.",
    payment_merchant_unverified:
      "A linked payment's merchant account needs verification.",
    native_payment_evidence_unverified:
      "The linked POS payment needs verification.",
    settlement_exception_still_blocks:
      "A reversal or escalation still needs Finance review.",
    settlement_invariant_failed: "The payout amounts do not balance.",
  };
  if (copy[key]) return copy[key];
  if (key.startsWith("membership_"))
    return "The full payment totals must agree with the payout.";
  if (key.startsWith("transaction_reversed"))
    return "A payment was reversed or needs further verification.";
  return "This payout has a check that requires Finance review.";
};

function Badge({ status }: { status: string }) {
  const posted = status === "posted",
    ready = status === "ready_to_post" || status === "ready_for_odoo";
  const waiting =
    status === "waiting_provider" || status === "confirmation_pending";
  const Icon = ready || posted ? Check : waiting ? Clock3 : AlertCircle;
  return (
    <span className={`s-badge ${ready || posted ? "s-good" : "s-warn"}`}>
      <Icon size={14} aria-hidden="true" />
      {posted
        ? "Posted to Odoo"
        : ready
          ? "Ready to post"
          : status === "confirmation_pending"
            ? "Confirmation pending"
            : status === "waiting_provider"
              ? "Waiting for provider"
              : "Needs attention"}
    </span>
  );
}

function Sheet({
  title,
  children,
  close,
  confirm = false,
  busy = false,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
  confirm?: boolean;
  busy?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const heading = useId();
  useEffect(() => {
    const previous =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    const dialog = ref.current;
    dialog?.showModal();
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      dialog?.close();
      document.body.style.overflow = overflow;
      previous?.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={`s-dialog ${confirm ? "s-confirm" : "s-sheet"}`}
      aria-labelledby={heading}
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) close();
      }}
    >
      <header className="s-dialog-head">
        <h2 id={heading}>{title}</h2>
        <button
          className="s-icon"
          type="button"
          aria-label="Close"
          disabled={busy}
          onClick={close}
        >
          <X size={21} />
        </button>
      </header>
      {children}
    </dialog>
  );
}

export const SettlementReviewPage = () => <SettlementWorkspace />;

export function SettlementWorkspace() {
  const { user, loading } = useAuth();
  if (loading) return <LoadingState label="Loading settlements" />;
  return user?.settlement_workspace_retired ? <SettlementMovedToOdoo /> : <LegacySettlementWorkspace />;
}

function LegacySettlementWorkspace() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  // AppShell owns the navigation query. Page state stays in the fragment so
  // its existing exact query matcher and sidebar remain unchanged.
  const params = new URLSearchParams(location.hash.slice(1));
  const cache = useQueryClient();
  const [drawer, setDrawer] = useState<Drawer>(null);
  const [payment, setPayment] = useState<Payment | null>(null);
  const [paymentSearch, setPaymentSearch] = useState("");
  const [paymentOffset, setPaymentOffset] = useState(0);
  const [candidateSearch, setCandidateSearch] = useState("");
  const [selectedCandidate, setSelectedCandidate] = useState<Candidate | null>(
    null,
  );
  const [bankSearch, setBankSearch] = useState("");
  const [selectedBank, setSelectedBank] = useState<number | null>(null);
  const [notice, setNotice] = useState("");
  const status = params.get("settlement_status") || "to_review";
  const search = params.get("settlement_search") || "";
  const offset = Math.max(0, Number(params.get("settlement_offset")) || 0);
  const limit = 20;
  const selected =
    params.get("payout") && params.get("provider")
      ? {
          provider_code: params.get("provider")!,
          settlement_reference: params.get("payout")!,
          merchant_account_id: params.get("merchant") || "",
        }
      : null;
  const canRead = !!user?.permissions.includes("settlement_status.read");
  const canReview = !!user?.permissions.includes("payment_verification.review");
  const canPost = !!user?.permissions.some((value) =>
    ["refund.approve", "exception.manage"].includes(value),
  );
  const change = (values: Record<string, string | null>, replace = true) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(values))
      value === null ? next.delete(key) : next.set(key, value);
    navigate(
      {
        pathname: location.pathname,
        search: location.search,
        hash: next.toString() ? `#${next}` : "",
      },
      { replace },
    );
  };
  const list = useQuery({
    queryKey: ["settlement-page", status, search, offset],
    enabled: canRead,
    queryFn: () =>
      api<Page<Payout>>(
        `/finance/settlements?status=${encodeURIComponent(status)}&search=${encodeURIComponent(search)}&limit=${limit}&offset=${offset}`,
      ),
  });
  const detail = useQuery({
    queryKey: [
      "settlement-payout",
      selected?.provider_code,
      selected?.merchant_account_id,
      selected?.settlement_reference,
    ],
    enabled: canRead && !!selected,
    queryFn: () => api<Detail>(endpoint(selected!)),
  });
  const payments = useQuery({
    queryKey: ["settlement-payments", selected, paymentSearch, paymentOffset],
    enabled: drawer === "payments" && !!selected,
    queryFn: () =>
      api<Page<Payment>>(
        endpoint(selected!, "/payments") +
          `&search=${encodeURIComponent(paymentSearch)}&limit=20&offset=${paymentOffset}`,
      ),
  });
  const candidates = useQuery({
    queryKey: ["settlement-candidates", payment?.id, candidateSearch],
    enabled: drawer === "link" && !!payment,
    queryFn: () =>
      api<{ items: Candidate[] }>(
        `/finance/settlement-transactions/${payment!.id}/candidates?search=${encodeURIComponent(candidateSearch)}`,
      ),
  });
  const banks = useQuery({
    queryKey: ["settlement-bank-candidates", selected, bankSearch],
    enabled: drawer === "bank" && !!selected && !detail.data?.bank_evidence,
    queryFn: () =>
      api<{ items: BankCandidate[] }>(
        endpoint(selected!, "/bank-candidates") +
          `&search=${encodeURIComponent(bankSearch)}`,
      ),
  });
  const accounts = useQuery({
    queryKey: ["settlement-accounts"],
    enabled: drawer === "accounts",
    queryFn: () =>
      api<{ items: AccountCheck[] }>("/finance/settlement-accounts"),
  });
  const refresh = async () => {
    await Promise.all([
      cache.invalidateQueries({ queryKey: ["settlement-payout"] }),
      cache.invalidateQueries({ queryKey: ["settlement-page"] }),
      cache.invalidateQueries({ queryKey: ["settlement-payments"] }),
    ]);
  };
  const mutation = useMutation({
    mutationFn: ({ path, body }: { path: string; body: object }) =>
      postJson<{ status: string }>(path, body),
    onSuccess: async (result) => {
      setDrawer(null);
      setSelectedCandidate(null);
      setSelectedBank(null);
      setNotice(
        result.status === "confirmation_pending"
          ? "Your request was sent. Odoo confirmation is still pending."
          : result.status === "posted"
            ? "The payout is posted to Odoo."
            : "The evidence was saved and the checks were updated.",
      );
      await refresh();
    },
    onError: async () => {
      await refresh();
    },
  });
  const close = () => {
    if (!mutation.isPending) {
      setDrawer(null);
      mutation.reset();
    }
  };
  const openPayment = (item: Payment) => {
    setPayment(item);
    setCandidateSearch(
      item.alternate_references?.[0] || item.transaction_reference,
    );
    setSelectedCandidate(null);
    mutation.reset();
    setDrawer("link");
  };
  const openPayout = (item: Payout) => {
    setNotice("");
    setPaymentOffset(0);
    setPaymentSearch("");
    change(
      {
        payout: item.settlement_reference,
        provider: item.provider_code,
        merchant: item.merchant_account_id,
      },
      false,
    );
  };
  const back = () => {
    setDrawer(null);
    change({ payout: null, provider: null, merchant: null });
  };
  if (!canRead)
    return (
      <BlockedState
        title="Finance access required"
        copy="Settlement records are available to authorized Finance staff."
      />
    );
  const p = detail.data;
  const summary = list.data?.summary || {};
  const reviewCount =
    (summary.action_needed || 0) +
    (summary.ready_to_post || 0) +
    (summary.confirmation_pending || 0);
  const ready = p?.status === "ready_to_post" || p?.status === "ready_for_odoo";
  const pending = p?.status === "confirmation_pending";
  const posted = p?.status === "posted";
  const retryOriginal =
    pending &&
    ["odoo_draft_requires_review", "odoo_posting_not_confirmed"].includes(
      p?.last_posting_error || "",
    );
  const reasons = [...new Set((p?.blocking_reasons || []).map(reasonCopy))];
  const primary = () => {
    mutation.reset();
    if (pending)
      mutation.mutate({ path: endpoint(p!, "/posting-status"), body: {} });
    else if (ready) setDrawer("confirm");
    else if (p?.first_issue) openPayment(p.first_issue);
    else if (
      p?.blocking_reasons.includes("bank_receipt_unverified") &&
      !p.blocking_reasons.includes("settlement_account_mapping_unverified")
    )
      setDrawer("bank");
    else setDrawer("accounts");
  };
  return (
    <section className="settlements-workspace">
      <div className="s-live" aria-live="polite" role="status">
        {notice}
      </div>
      {!selected ? (
        <>
          <header className="s-page-head">
            <div>
              <h1>Settlements</h1>
              <p>Review provider payouts and record them in Odoo.</p>
            </div>
            <div className="s-header-actions">
              <button
                type="button"
                className="s-link"
                onClick={() => setDrawer("accounts")}
              >
                View account checks <ArrowRight size={15} />
              </button>
              <details className="s-more">
                <summary>More</summary>
                <button
                  type="button"
                  onClick={(event) => {
                    const menu = event.currentTarget.closest("details");
                    if (menu) menu.open = false;
                    setDrawer("reports");
                  }}
                >
                  View reports
                </button>
              </details>
            </div>
          </header>
          <nav className="s-section-tabs" aria-label="Finance workspace">
            <button type="button" onClick={() => navigate("/finance-review")}>
              Order finance
            </button>
            <span aria-current="page">Settlements</span>
          </nav>
          <div className="s-tools">
            <div className="s-filter-group" aria-label="Payout status">
              {[
                ["to_review", "To review", reviewCount],
                [
                  "waiting_provider",
                  "Waiting for provider",
                  summary.waiting_provider || 0,
                ],
                ["posted", "Posted", summary.posted || 0],
              ].map(([key, label, count]) => (
                <button
                  type="button"
                  key={key}
                  aria-pressed={status === key}
                  onClick={() =>
                    change({
                      settlement_status: String(key),
                      settlement_offset: null,
                    })
                  }
                >
                  {label}
                  <span>{list.data ? count : "—"}</span>
                </button>
              ))}
            </div>
            <label className="s-search">
              <Search size={17} aria-hidden="true" />
              <input
                aria-label="Search payouts"
                placeholder="Search payout, reference or bank"
                value={search}
                onChange={(event) =>
                  change({
                    settlement_search: event.target.value || null,
                    settlement_offset: null,
                  })
                }
              />
            </label>
          </div>
          {list.isLoading && <LoadingState label="Loading payouts" />}
          {list.isError && (
            <ErrorState
              message="Payouts could not be loaded. Existing records have not been changed."
              onRetry={() => void list.refetch()}
            />
          )}
          {list.data && (
            <>
              <div className="s-list-caption">
                <strong>
                  {list.data.total}{" "}
                  {list.data.total === 1 ? "payout" : "payouts"}
                  {status === "to_review" ? " to review" : ""}
                </strong>
                <span>
                  {status === "to_review"
                    ? "Needs attention first"
                    : "Latest payouts"}
                </span>
              </div>
              {list.data.items.length ? (
                <div className="s-table-wrap">
                  <table className="s-table">
                    <thead>
                      <tr>
                        <th>Payout</th>
                        <th>Receiving bank</th>
                        <th>Net payout</th>
                        <th>Next step</th>
                        <th>
                          <span className="s-sr-only">Action</span>
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {list.data.items.map((item) => (
                        <tr key={item.id}>
                          <td>
                            <button
                              type="button"
                              className="s-payout-button"
                              onClick={() => openPayout(item)}
                            >
                              {provider(item.provider_code)} ·{" "}
                              {item.account_label ||
                                "Account needs verification"}
                            </button>
                            <small>
                              {item.settlement_reference} ·{" "}
                              {day(item.settlement_date)}
                            </small>
                          </td>
                          <td>
                            {item.bank_label || "Bank not verified"}
                            <small>
                              {item.bank_last4
                                ? `•••• ${item.bank_last4}`
                                : "Check receiving account"}
                            </small>
                          </td>
                          <td className="s-amount">
                            {amounts(item.net_amount, item.currency || "NGN")}
                          </td>
                          <td>
                            <Badge status={item.status} />
                            <small>
                              {item.data_error
                                ? "This record needs review"
                                : item.status === "ready_to_post"
                                  ? `${item.matched_count} payments matched`
                                  : item.status === "confirmation_pending"
                                    ? "Check the original posting"
                                    : item.open_exception_count
                                      ? `${item.open_exception_count} checks need attention`
                                      : !item.bank_evidence
                                        ? "Bank receipt needs checking"
                                        : "Open the payout to review"}
                            </small>
                          </td>
                          <td>
                            <button
                              type="button"
                              className="s-link"
                              aria-label={`Review payout ${item.settlement_reference}`}
                              onClick={() => openPayout(item)}
                            >
                              {item.status === "ready_to_post"
                                ? "Review payout"
                                : item.status === "posted"
                                  ? "View payout"
                                  : "Review checks"}
                              <ArrowRight size={15} />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState
                  title={
                    search ? "No matching payouts" : "No payouts in this view"
                  }
                  copy={
                    search
                      ? "Try a different payout, reference or bank."
                      : "Payouts will appear after the configured accounts have been checked. View account checks for collection status."
                  }
                />
              )}
              <div className="s-pager">
                <span>
                  {list.data.total
                    ? `Showing ${offset + 1}–${Math.min(offset + limit, list.data.total)} of ${list.data.total}`
                    : ""}
                </span>
                <div>
                  <button
                    type="button"
                    disabled={offset === 0}
                    onClick={() =>
                      change({
                        settlement_offset: String(Math.max(0, offset - limit)),
                      })
                    }
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={offset + limit >= list.data.total}
                    onClick={() =>
                      change({ settlement_offset: String(offset + limit) })
                    }
                  >
                    Next
                  </button>
                </div>
                <span>Posting requires Finance confirmation.</span>
              </div>
            </>
          )}
        </>
      ) : (
        <>
          <button className="s-back" type="button" onClick={back}>
            <ArrowLeft size={16} />
            All settlements
          </button>
          {detail.isLoading && <LoadingState label="Loading payout evidence" />}
          {detail.isError && (
            <ErrorState
              message="This payout could not be loaded. You can return to the queue and review another payout."
              onRetry={() => void detail.refetch()}
            />
          )}
          {p && (
            <>
              <header className="s-review-head">
                <div>
                  <h1>Review payout</h1>
                  <p>
                    {provider(p.provider_code)} · {p.account_label}{" "}
                    <span>/</span> {p.settlement_reference} <span>/</span>{" "}
                    {day(p.settlement_date)}
                  </p>
                </div>
                <div className="s-net">
                  <small>Net payout</small>
                  <strong>{amounts(p.net_amount, p.currency || "NGN")}</strong>
                </div>
              </header>
              <div className="s-progress" aria-label="Payout progress">
                <span>
                  <CheckCircle2
                    size={16}
                    className={
                      p.provider_status === "success" ? "s-green" : "s-neutral"
                    }
                  />
                  {p.provider_status === "success"
                    ? "Provider paid"
                    : "Provider payout unconfirmed"}
                </span>
                <i />
                <span>
                  {ready || posted || pending ? (
                    <CheckCircle2 size={16} className="s-green" />
                  ) : (
                    <AlertCircle size={16} className="s-amber" />
                  )}
                  {posted || pending
                    ? "Finance confirmed"
                    : ready
                      ? "Checks complete"
                      : "Checks need attention"}
                </span>
                <i />
                <span
                  className={
                    posted ? "s-green" : pending ? "s-amber" : "s-neutral"
                  }
                >
                  {posted
                    ? "Posted to Odoo"
                    : pending
                      ? "Odoo confirmation pending"
                      : ready
                        ? "Awaiting Finance confirmation"
                        : "Awaiting review"}
                </span>
              </div>
              {posted && p.open_exception_count > 0 && (
                <p className="s-error" role="alert">
                  Provider evidence changed after posting. Finance must review
                  the original Odoo entry; no replacement entry has been
                  created.
                </p>
              )}
              <div className="s-review-grid">
                <div className="s-review-content">
                  {p.first_issue && !ready && !posted && !pending ? (
                    <>
                      <section className="s-issue">
                        <AlertCircle size={23} />
                        <div>
                          <h2>
                            {p.first_issue.exceptions?.find(
                              (item) => item.status === "open",
                            )?.summary || "This payment needs a verified match"}
                          </h2>
                          <p>
                            The provider includes this payment in the payout.
                            Review its verified payment record before posting.
                          </p>
                        </div>
                      </section>
                      <section>
                        <h2>Payment to check</h2>
                        <div className="s-payment-context">
                          <div>
                            <PaymentReference
                              payment={p.first_issue}
                              providerCode={p.provider_code}
                            />
                            <p>
                              {provider(p.provider_code)} · {p.account_label}
                            </p>
                          </div>
                          <strong className="s-big-amount">
                            {amounts(
                              p.first_issue.gross_amount,
                              p.currency || "NGN",
                            )}
                          </strong>
                        </div>
                        <button
                          type="button"
                          className="s-link"
                          onClick={() => setDrawer("payments")}
                        >
                          View all payments <ArrowRight size={15} />
                        </button>
                      </section>
                    </>
                  ) : null}
                  <section>
                    <h2>Receiving bank</h2>
                    <div className="s-bank">
                      <div>
                        <h3>
                          {p.bank_label || "Bank not verified"}{" "}
                          {p.bank_last4 && <span>•••• {p.bank_last4}</span>}
                        </h3>
                        <p>{p.account_label}</p>
                      </div>
                      <button
                        type="button"
                        className="s-link"
                        onClick={() => {
                          mutation.reset();
                          setDrawer("bank");
                        }}
                      >
                        {p.bank_evidence
                          ? "View bank evidence"
                          : "Check bank receipt"}
                        <ExternalLink size={14} />
                      </button>
                    </div>
                    <p
                      className={
                        p.bank_evidence?.eligible
                          ? "s-green s-inline"
                          : "s-amber s-inline"
                      }
                    >
                      {p.bank_evidence?.eligible ? (
                        <Check size={16} />
                      ) : (
                        <AlertCircle size={16} />
                      )}
                      {p.bank_evidence?.eligible
                        ? "Bank receipt matched to this payout"
                        : "Bank receipt has not been verified"}
                    </p>
                  </section>
                  <section>
                    <div className="s-heading-line">
                      <h2>Payout breakdown</h2>
                      <small>{p.currency}</small>
                    </div>
                    <dl className="s-breakdown">
                      <div>
                        <dt>Customer payments</dt>
                        <dd>{amounts(p.gross_amount, p.currency || "NGN")}</dd>
                      </div>
                      <div>
                        <dt>Provider fees</dt>
                        <dd>− {amounts(p.fee_amount, p.currency || "NGN")}</dd>
                      </div>
                      {Number(p.adjustment_amount || 0) !== 0 && (
                        <div>
                          <dt>Provider adjustments</dt>
                          <dd>
                            {amounts(p.adjustment_amount, p.currency || "NGN")}
                          </dd>
                        </div>
                      )}
                      <div className="s-total">
                        <dt>Net payout</dt>
                        <dd>{amounts(p.net_amount, p.currency || "NGN")}</dd>
                      </div>
                    </dl>
                  </section>
                  <section className="s-payment-summary">
                    <div className="s-heading-line">
                      <strong className="s-inline">
                        <CheckCircle2
                          size={17}
                          className={
                            p.matched_count === p.transaction_count &&
                            p.membership_complete
                              ? "s-green"
                              : "s-neutral"
                          }
                        />
                        {p.matched_count} of {p.transaction_count} payments
                        matched
                      </strong>
                      <button
                        type="button"
                        className="s-link"
                        onClick={() => setDrawer("payments")}
                      >
                        View payments <ArrowRight size={15} />
                      </button>
                    </div>
                    <p>
                      {p.membership_complete
                        ? "The provider payment list has been collected."
                        : "The full payment list still needs to be collected."}
                    </p>
                  </section>
                </div>
                <aside
                  className={`s-action-panel ${pending ? "s-action-warn" : posted ? "s-action-good" : ""}`}
                >
                  <Badge status={p.status} />
                  <h2>
                    {posted
                      ? "This payout is recorded"
                      : pending
                        ? "We are checking with Odoo"
                        : ready
                          ? "Confirm this payout"
                          : p.first_issue
                            ? "Find the matching payment"
                            : p.blocking_reasons.includes(
                                  "bank_receipt_unverified",
                                )
                              ? "Verify the bank receipt"
                              : "Review the required checks"}
                  </h2>
                  <p>
                    {posted
                      ? "The receipt and provider fees are recorded in one accounting entry."
                      : pending
                        ? "Your posting request was sent, but confirmation did not arrive. The entry may already exist."
                        : ready
                          ? "The checks are complete. Review the payout, then confirm the accounting entry."
                          : p.first_issue
                            ? "Search for the verified payment and link it to this payout."
                            : reasons[0] ||
                              "Review this payout's evidence before posting."}
                  </p>
                  {posted ? (
                    <>
                      {p.odoo_move_name && <strong>{p.odoo_move_name}</strong>}
                      {p.odoo_url && (
                        <a
                          className="s-primary"
                          href={p.odoo_url}
                          target="_blank"
                          rel="noreferrer"
                        >
                          View Odoo entry <ExternalLink size={16} />
                        </a>
                      )}
                      <small>
                        Confirmed by{" "}
                        {p.closed_by || p.posting_requested_by || "Finance"}
                        <br />
                        {dateTime(p.posted_at)}
                      </small>
                    </>
                  ) : (
                    <>
                      <button
                        type="button"
                        className={pending ? "s-secondary" : "s-primary"}
                        disabled={
                          detail.isError ||
                          detail.isFetching ||
                          mutation.isPending ||
                          (ready ? !canPost : !canReview)
                        }
                        onClick={primary}
                      >
                        {mutation.isPending
                          ? "Checking…"
                          : pending
                            ? "Check posting status"
                            : ready
                              ? "Post to Odoo"
                              : p.first_issue
                                ? "Find matching payment"
                                : p.blocking_reasons.includes(
                                      "bank_receipt_unverified",
                                    ) &&
                                    !p.blocking_reasons.includes(
                                      "settlement_account_mapping_unverified",
                                    )
                                  ? "Check bank receipt"
                                  : "View account checks"}
                        {!pending && <ArrowRight size={16} />}
                      </button>
                      <small>
                        {pending
                          ? "We will check for the original entry before another attempt is considered."
                          : ready
                            ? "You will review a final confirmation before anything is posted."
                            : "Posting is blocked until the required checks are resolved. Other payouts can continue."}
                      </small>
                      {(ready ? !canPost : !canReview) && (
                        <p>
                          Your role can view this payout. An authorized Finance
                          colleague must complete this action.
                        </p>
                      )}
                    </>
                  )}
                  {retryOriginal && (
                    <button
                      type="button"
                      className="s-link"
                      disabled={!canPost || mutation.isPending}
                      onClick={() => {
                        mutation.reset();
                        setDrawer("confirm");
                      }}
                    >
                      Retry original posting
                    </button>
                  )}
                  {mutation.isError && (
                    <p role="alert">
                      The action could not be confirmed. Review the latest
                      payout status before trying again.
                    </p>
                  )}
                </aside>
              </div>
              <details className="s-activity">
                <summary>Source details &amp; activity</summary>
                <dl>
                  <dt>Merchant account</dt>
                  <dd>{p.merchant_account_id || "Unverified"}</dd>
                  <dt>Last evidence check</dt>
                  <dd>{dateTime(p.last_checked_at)}</dd>
                  <dt>Finance confirmation</dt>
                  <dd>{p.posting_requested_by || "Not confirmed"}</dd>
                  <dt>Odoo entry</dt>
                  <dd>{p.odoo_move_name || "Not confirmed"}</dd>
                </dl>
                {reasons.length > 0 && !posted && (
                  <>
                    <h3>Checks before posting</h3>
                    <ul>
                      {reasons.map((reason) => (
                        <li key={reason}>{reason}</li>
                      ))}
                    </ul>
                  </>
                )}
              </details>
            </>
          )}
        </>
      )}
      {drawer && (
        <Sheet
          title={
            drawer === "reports"
              ? "Settlement reports"
              : drawer === "confirm"
                ? retryOriginal
                  ? "Retry the original posting?"
                  : "Post this payout to Odoo?"
                : drawer === "link"
                  ? "Link a verified payment"
                  : drawer === "payments"
                    ? "Payout payments"
                    : drawer === "accounts"
                      ? "Account checks"
                      : "Bank receipt evidence"
          }
          confirm={drawer === "confirm"}
          busy={mutation.isPending}
          close={close}
        >
          {drawer === "confirm" && p && (
            <>
              <p className="s-subtitle">
                {provider(p.provider_code)} · {p.account_label} /{" "}
                {p.settlement_reference}
              </p>
              <div className="s-confirm-total">
                <small>Receiving bank</small>
                <strong>
                  {p.bank_label}　•••• {p.bank_last4}
                </strong>
                <b>{amounts(p.net_amount, p.currency || "NGN")}</b>
                <small>
                  {amounts(p.gross_amount, p.currency || "NGN")} payments −{" "}
                  {amounts(p.fee_amount, p.currency || "NGN")} provider fees
                  {Number(p.adjustment_amount || 0) !== 0 &&
                    ` + ${amounts(p.adjustment_amount, p.currency || "NGN")} adjustments`}
                </small>
              </div>
              <p>
                {retryOriginal
                  ? "Odoo will resume the original posting using the same reference. If the entry already exists, it will return that entry."
                  : "This records the payout and fees in Odoo. It does not transfer money."}
              </p>
              <div className="s-dialog-actions">
                <button
                  type="button"
                  className="s-secondary"
                  disabled={mutation.isPending}
                  onClick={close}
                >
                  Go back
                </button>
                <button
                  type="button"
                  className="s-primary"
                  disabled={
                    detail.isError ||
                    detail.isFetching ||
                    (!ready && !retryOriginal) ||
                    !canPost ||
                    mutation.isPending
                  }
                  onClick={() =>
                    mutation.mutate({
                      path: endpoint(p, "/post-to-odoo"),
                      body: {
                        review_token: p.review_token,
                        ...(retryOriginal ? { retry_original: true } : {}),
                      },
                    })
                  }
                >
                  {mutation.isPending ? "Confirming…" : "Confirm & post"}
                </button>
              </div>
            </>
          )}
          {drawer === "payments" && (
            <>
              <label className="s-search">
                <Search size={17} />
                <input
                  autoFocus
                  aria-label="Search payout payments"
                  placeholder="Search transaction reference or ID"
                  value={paymentSearch}
                  onChange={(event) => {
                    setPaymentSearch(event.target.value);
                    setPaymentOffset(0);
                  }}
                />
              </label>
              {payments.isLoading && <LoadingState label="Loading payments" />}
              {payments.isError && (
                <ErrorState
                  message="Payments could not be loaded."
                  onRetry={() => void payments.refetch()}
                />
              )}
              {payments.data && (
                <>
                  <div className="s-drawer-rows">
                    {payments.data.items.map((item) => (
                      <div className="s-drawer-row" key={item.id}>
                        <div>
                          <PaymentReference
                            payment={item}
                            providerCode={p?.provider_code || ""}
                          />
                          <small>
                            {item.matched
                              ? "Matched"
                              : "Needs a verified match"}
                          </small>
                        </div>
                        <strong>
                          {amounts(item.gross_amount, item.currency || "NGN")}
                        </strong>
                        {!item.matched && (
                          <button
                            className="s-link"
                            type="button"
                            disabled={!canReview}
                            onClick={() => openPayment(item)}
                          >
                            Review match <ArrowRight size={14} />
                          </button>
                        )}
                      </div>
                    ))}
                    {!payments.data.items.length && (
                      <p>No payments match this search.</p>
                    )}
                  </div>
                  <div className="s-pager">
                    <span>{payments.data.total} payments</span>
                    <div>
                      <button
                        type="button"
                        disabled={!paymentOffset}
                        onClick={() =>
                          setPaymentOffset(Math.max(0, paymentOffset - 20))
                        }
                      >
                        Previous
                      </button>
                      <button
                        type="button"
                        disabled={paymentOffset + 20 >= payments.data.total}
                        onClick={() => setPaymentOffset(paymentOffset + 20)}
                      >
                        Next
                      </button>
                    </div>
                  </div>
                </>
              )}
            </>
          )}
          {drawer === "link" && payment && (
            <>
              <p className="s-subtitle">
                Payout {p?.settlement_reference} · {p?.account_label}
              </p>
              <div className="s-confirm-total">
                <small>
                  Payment reported by {p && provider(p.provider_code)}
                </small>
                <PaymentReference
                  payment={payment}
                  providerCode={p?.provider_code || ""}
                />
                <b>
                  {amounts(payment.gross_amount, payment.currency || "NGN")}
                </b>
              </div>
              <label className="s-label">
                Search verified payments
                <span className="s-search">
                  <Search size={17} />
                  <input
                    autoFocus
                    value={candidateSearch}
                    onChange={(event) => {
                      setCandidateSearch(event.target.value);
                      setSelectedCandidate(null);
                    }}
                    placeholder="Receipt or payment reference"
                  />
                </span>
              </label>
              <small>Results stay within this merchant account.</small>
              {candidates.isLoading && (
                <LoadingState label="Searching verified payments" />
              )}
              {candidates.isError && (
                <ErrorState
                  message="Verified payment search is unavailable. The issue remains open."
                  onRetry={() => void candidates.refetch()}
                />
              )}
              {candidates.data && (
                <div className="s-candidates">
                  {candidates.data.items.map((item) => (
                    <label
                      key={`${item.model}:${item.id}`}
                      className={
                        selectedCandidate === item
                          ? "s-candidate s-selected"
                          : "s-candidate"
                      }
                    >
                      <input
                        type="radio"
                        name="settlement-payment"
                        checked={selectedCandidate === item}
                        onChange={() => setSelectedCandidate(item)}
                      />
                      <span>
                        <strong>{item.reference}</strong>
                        <small>
                          {item.model === "pos.payment"
                            ? "Verified POS payment"
                            : "Verified customer payment"}
                        </small>
                        <small>
                          {item.currency} · {p?.account_label}
                        </small>
                      </span>
                      <strong>{amounts(item.amount, item.currency)}</strong>
                    </label>
                  ))}
                  {!candidates.data.items.length && (
                    <p>
                      No verified payment was found. Try another reference or
                      leave this issue open for Finance review.
                    </p>
                  )}
                </div>
              )}
              <p>
                Linking connects an existing payment to this payout. It does not
                create another customer payment.
              </p>
              <div className="s-dialog-actions">
                <button
                  className="s-secondary"
                  type="button"
                  disabled={mutation.isPending}
                  onClick={() => setDrawer("payments")}
                >
                  Back to payments
                </button>
                <button
                  className="s-primary"
                  type="button"
                  disabled={
                    !selectedCandidate ||
                    !canReview ||
                    mutation.isPending ||
                    !payment.exceptions?.some((item) => item.status === "open")
                  }
                  onClick={() => {
                    const exception = payment.exceptions?.find(
                      (item) => item.status === "open",
                    );
                    if (exception && selectedCandidate)
                      mutation.mutate({
                        path: `/finance/settlement-exceptions/${exception.id}/resolve`,
                        body: {
                          action: "attach_missing_payment",
                          ...(selectedCandidate.model === "pos.payment"
                            ? { odoo_payment_id: selectedCandidate.id }
                            : {
                                payment_verification_id: selectedCandidate.id,
                              }),
                        },
                      });
                  }}
                >
                  {mutation.isPending ? "Linking…" : "Link payment"}
                </button>
              </div>
            </>
          )}
          {drawer === "bank" && p && (
            <>
              {p.bank_evidence ? (
                <>
                  <p className="s-inline s-green">
                    <CheckCircle2 size={18} />
                    Bank receipt verified
                  </p>
                  <div className="s-confirm-total">
                    <strong>
                      {p.bank_label}　•••• {p.bank_last4}
                    </strong>
                    <b>
                      {amounts(p.bank_evidence.amount, p.currency || "NGN")}
                    </b>
                    <span>{p.bank_evidence.reference}</span>
                    <small>{day(p.bank_evidence.date)}</small>
                  </div>
                  <p>
                    Verified by {p.bank_evidence.verified_by}
                    <br />
                    {dateTime(p.bank_evidence.verified_at)}
                  </p>
                </>
              ) : (
                <>
                  <p>
                    Match the net payout to a bank transaction already imported
                    into Odoo. This checks Odoo records; it does not connect to
                    your bank.
                  </p>
                  <label className="s-search">
                    <Search size={17} />
                    <input
                      autoFocus
                      aria-label="Search bank receipts"
                      value={bankSearch}
                      onChange={(event) => {
                        setBankSearch(event.target.value);
                        setSelectedBank(null);
                      }}
                      placeholder="Search bank receipt reference"
                    />
                  </label>
                  {banks.isLoading && (
                    <LoadingState label="Loading bank evidence" />
                  )}
                  {banks.isError && (
                    <ErrorState
                      message="Bank evidence could not be loaded. Check the account setup and try again."
                      onRetry={() => void banks.refetch()}
                    />
                  )}
                  {banks.data && (
                    <div className="s-candidates">
                      {banks.data.items.map((item) => (
                        <label
                          key={item.id}
                          className={
                            selectedBank === item.id
                              ? "s-candidate s-selected"
                              : "s-candidate"
                          }
                        >
                          <input
                            type="radio"
                            name="bank-receipt"
                            checked={selectedBank === item.id}
                            onChange={() => setSelectedBank(item.id)}
                          />
                          <span>
                            <strong>{item.reference}</strong>
                            <small>
                              {item.bank} · {day(item.date)}
                            </small>
                          </span>
                          <strong>
                            {amounts(item.amount, p.currency || "NGN")}
                          </strong>
                        </label>
                      ))}
                      {!banks.data.items.length && (
                        <div>
                          <strong>No matching bank transaction found in Odoo.</strong>
                          <p>Check the search reference, receiving bank and net amount first. If the deposit has not been imported yet:</p>
                          <ol className="s-bank-import-steps">
                            <li>Download the statement for {p.bank_label || "the receiving bank"}{p.bank_last4 ? ` ending ${p.bank_last4}` : ""}.</li>
                            <li>In Odoo, open Accounting → the receiving bank journal → Import file, then import its actual transactions.</li>
                            <li>Return here and reopen this check to select the matching deposit.</li>
                          </ol>
                        </div>
                      )}
                    </div>
                  )}
                  <div className="s-dialog-actions">
                    <button
                      className="s-secondary"
                      type="button"
                      disabled={mutation.isPending}
                      onClick={close}
                    >
                      Cancel
                    </button>
                    <button
                      className="s-primary"
                      type="button"
                      disabled={
                        !selectedBank || !canReview || mutation.isPending
                      }
                      onClick={() =>
                        mutation.mutate({
                          path: endpoint(p, "/verify-bank"),
                          body: {
                            statement_line_id: selectedBank,
                            review_token: p.review_token,
                          },
                        })
                      }
                    >
                      {mutation.isPending
                        ? "Verifying…"
                        : "Verify this receipt"}
                    </button>
                  </div>
                </>
              )}
            </>
          )}
          {drawer === "reports" && (
            <>
              <p>
                All payout statuses for the current search, grouped by currency.
                These are provider-reported amounts; pending and unverified
                payouts are not confirmed bank receipts.
              </p>
              <h3>Settlements in view</h3>
              {list.isError && (
                <p role="alert">
                  The report could not be refreshed. Values may be stale.
                </p>
              )}
              {list.data?.reports?.length ? (
                <div className="s-drawer-rows">
                  {list.data.reports.map((row) => (
                    <div
                      className="s-drawer-row"
                      key={`${row.status}:${row.currency}`}
                    >
                      <div>
                        <Badge status={row.status} />
                        <small>
                          {row.payout_count} payouts · {row.currency}
                        </small>
                      </div>
                      <strong>{amounts(row.net_amount, row.currency)}</strong>
                    </div>
                  ))}
                </div>
              ) : (
                <p>No report totals are available for this search.</p>
              )}
            </>
          )}
          {drawer === "accounts" && (
            <>
              <p>
                Check each merchant account separately. Unavailable checks can
                hide newer payouts; existing records remain available.
              </p>
              {accounts.isLoading && (
                <LoadingState label="Loading account checks" />
              )}
              {accounts.isError && (
                <ErrorState
                  message="Account checks could not be loaded."
                  onRetry={() => void accounts.refetch()}
                />
              )}
              {accounts.data && (
                <div className="s-drawer-rows">
                  {accounts.data.items.map((item) => (
                    <article
                      className="s-account"
                      key={`${item.provider_code}:${item.merchant_account_id}`}
                    >
                      <h3>
                        {provider(item.provider_code)} · {item.label}
                      </h3>
                      <p>
                        {item.bank_label || "Bank not configured"}
                        {item.bank_last4 && ` · •••• ${item.bank_last4}`}
                      </p>
                      <p
                        className={
                          item.error || !item.last_success_at
                            ? "s-amber"
                            : "s-green"
                        }
                      >
                        {item.error
                          ? "Account check needs attention"
                          : item.last_success_at
                            ? "Last collection completed"
                            : "Not checked yet"}
                      </p>
                      <small>
                        Last successful check: {dateTime(item.last_success_at)}
                      </small>
                      {item.error && (
                        <p>
                          The integration administrator must review this
                          connection or its evidence. Other accounts can
                          continue.
                        </p>
                      )}
                    </article>
                  ))}
                  {!accounts.data.items.length && (
                    <p>
                      No settlement accounts are configured. Your integration
                      administrator must complete the account setup; no payout
                      receipt is being assumed.
                    </p>
                  )}
                </div>
              )}
            </>
          )}
          {mutation.isError && (
            <p className="s-error" role="alert">
              The action was not confirmed. The latest checks have been
              refreshed; review them before continuing.
            </p>
          )}
        </Sheet>
      )}
    </section>
  );
}
