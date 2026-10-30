import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, apiBlob, postJson } from "../../shared/api/client";
import { dateTime, money } from "../../shared/formatting/format";

export type FinancialConfirmation = {
  id: string; source: "finance_manual"; purpose?: "refund" | "additional_payment"; amount: string; currency: string;
  reference: string; bank_name: string; paid_at: string; confirmed_by: string; confirmed_at: string;
  odoo_journal?: { id: number; name: string; company_id: number; currency: string; purpose: string };
};

export function FinancialPaymentConfirmation({ orderId, amount, currency, decisionHash, confirmation, refresh, onBusyChange, disabled = false, purpose = "refund", journalRequired = false }: {
  orderId: string; amount: string; currency: string; confirmation?: FinancialConfirmation | null;
  refresh: () => Promise<void>; onBusyChange: (busy: boolean) => void;
  disabled?: boolean;
  purpose?: "refund" | "additional_payment";
  decisionHash: string;
  journalRequired?: boolean;
}) {
  const isRefund=purpose==="refund";
  const action=isRefund ? "Confirm bank refund paid" : "Confirm additional payment received";
  const [bank, setBank] = useState("");
  const [reference, setReference] = useState("");
  const [paidAt, setPaidAt] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [journalId, setJournalId] = useState("");
  const journals = useQuery({
    queryKey: ["financial-journals", orderId, purpose],
    queryFn: () => api<{ items: Array<{ id: number; name: string }> }>(`/orders/${orderId}/stock-resolutions/financial-journals?purpose=${purpose}`),
    enabled: journalRequired && !confirmation?.odoo_journal,
  });
  const bindJournal = useMutation({ mutationFn: () => postJson(
    `/orders/${orderId}/stock-resolutions/financial-receipts/${confirmation!.id}/journal`,
    { journal_id: Number(journalId), decision_hash: decisionHash }), onSettled: refresh });
  const save = useMutation({ mutationFn: () => {
    const body = new FormData();
    body.set("bank_name", bank.trim()); body.set("transaction_reference", reference.trim());
    body.set("amount", amount); body.set("currency", currency);
    body.set("decision_hash", decisionHash);
    body.set("paid_at", new Date(paidAt).toISOString()); body.set("confirmed", "true");
    body.set("receipt_file", file!);
    if (journalRequired) body.set("journal_id", journalId);
    return api(`/orders/${orderId}/stock-resolutions/${isRefund ? "refund-paid" : "additional-payment-received"}`, { method: "POST", body });
  }, onSettled: refresh });
  const download = useMutation({ mutationFn: async () => {
    const blob = await apiBlob(`/orders/${orderId}/stock-resolutions/${isRefund ? "refund-receipts" : "financial-receipts"}/${confirmation!.id}`);
    if (!blob) return;
    const url = URL.createObjectURL(blob); const anchor = document.createElement("a");
    anchor.href = url; anchor.download = `financial-receipt-${confirmation!.id}`; anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } });
  const busy = save.isPending || download.isPending || bindJournal.isPending;
  useEffect(() => { onBusyChange(busy); return () => onBusyChange(false); }, [busy, onBusyChange]);
  const validJournal = !journalRequired || journals.data?.items.some(journal => String(journal.id) === journalId);
  const journalPicker = <>
    <label>Business account<select required value={journalId} disabled={journals.isPending || busy || disabled} onChange={event => setJournalId(event.target.value)}>
      <option value="">Choose the account used for this transfer</option>
      {journals.data?.items.map(journal => <option key={journal.id} value={journal.id}>{journal.name}</option>)}
    </select></label>
    {journals.error ? <p role="alert" className="form-error">{journals.error.message}</p> : journals.isSuccess && !journals.data?.items.length ? <p role="alert">No configured business account is available for this transfer. Finance must check the Odoo journal setup.</p> : null}
  </>;
  if(confirmation && (confirmation.purpose ?? "refund")!==purpose)return <p role="alert">The recorded transfer needs Finance review before continuing.</p>;
  if (confirmation) return <section aria-label={isRefund ? "Refund payment confirmation" : "Additional payment confirmation"} className="pending-sheet-section">
    <h4>{isRefund ? "Refund paid" : "Additional payment received"} · Finance confirmed</h4>
    <p>{money(confirmation.amount)} · {confirmation.bank_name} · {confirmation.reference}</p>
    {confirmation.odoo_journal ? <p>Business account: {confirmation.odoo_journal.name}</p> : journalRequired ? <p role="alert">Finance must select the business account before native posting can finish.</p> : null}
    {journalRequired && !confirmation.odoo_journal ? <form onSubmit={event => {
      event.preventDefault(); if (validJournal && !busy && !disabled) bindJournal.mutate();
    }}>
      {journalPicker}
      <button type="submit" className="dub-button dub-button-primary" disabled={!validJournal || busy || disabled}>Save business account</button>
      {bindJournal.error ? <p role="alert" className="form-error">{bindJournal.error.message}</p> : null}
    </form> : null}
    <small>{confirmation.confirmed_by} · {dateTime(confirmation.confirmed_at)}</small>
    <p>This is Finance’s confirmation after checking the receipt. It is not an automatic bank check. Order changes must still finish before picking resumes.</p>
    <button className="dub-button dub-button-outline" type="button" disabled={busy || disabled} onClick={() => download.mutate()}>Download transfer receipt</button>
    {download.error ? <p role="alert" className="form-error">{download.error.message}</p> : null}
  </section>;
  const valid = confirmed && validJournal && bank.trim().length >= 2 && reference.trim().length >= 3 && paidAt && file && file.size <= 5 * 1024 * 1024;
  return <form aria-label={action} className="pending-sheet-section" onSubmit={event => { event.preventDefault(); if (valid && !busy && !disabled) save.mutate(); }}>
    <h4>{action}</h4>
    <p>{isRefund ? "Refund due" : "Additional payment due"}: {money(amount)}. Approval alone does not confirm payment.</p>
    {journalRequired ? journalPicker : null}
    <label>Bank or transfer provider<input required maxLength={120} value={bank} onChange={event => setBank(event.target.value)} /></label>
    <label>Transfer reference<input required minLength={3} maxLength={255} value={reference} onChange={event => setReference(event.target.value)} /></label>
    <label>Transfer date and time<input required type="datetime-local" value={paidAt} onChange={event => setPaidAt(event.target.value)} /></label>
    <label>Transfer receipt<input required type="file" accept="application/pdf,image/jpeg,image/png,image/webp" onChange={event => setFile(event.target.files?.[0] || null)} /></label>
    <small>PDF, JPG, PNG or WEBP · up to 5 MB · visible only to Finance.</small>
    {file && file.size > 5 * 1024 * 1024 ? <p role="alert" className="form-error">Keep the receipt under 5 MB.</p> : null}
    <label className="stock-consent"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} /><span>{isRefund ? "I checked the transfer receipt and confirm that Finance paid this refund to the customer." : "I checked the receipt and confirm that the customer’s additional payment was received."}</span></label>
    <button type="submit" className="dub-button dub-button-primary" disabled={!valid || busy || disabled}>{save.isPending ? "Recording…" : isRefund ? "Confirm refund paid" : "Confirm payment received"}</button>
    {save.error ? <p role="alert" className="form-error">{save.error.message}</p> : null}
  </form>;
}
