import type { SettlementReviewTransaction } from "../../shared/api/types";

export function PaymentReference({
  payment,
  providerCode,
}: {
  payment: Pick<
    SettlementReviewTransaction,
    "transaction_reference" | "alternate_references"
  >;
  providerCode: string;
}) {
  // Paystack's stable row identity is its numeric ID. Its supplied reference
  // is retained first in alternate_references by the settlement adapter.
  const numericPaystackId =
    providerCode === "paystack" && /^\d+$/.test(payment.transaction_reference);
  const reference = numericPaystackId
    ? payment.alternate_references?.find(
        (value) => value.trim() && value !== payment.transaction_reference,
      )
    : payment.transaction_reference;

  return (
    <div className="s-payment-reference">
      <small>{reference ? "Transaction reference" : "Paystack transaction ID"}</small>
      <strong>{reference || payment.transaction_reference}</strong>
      {numericPaystackId && reference && (
        <small>Paystack transaction ID: {payment.transaction_reference}</small>
      )}
      {!reference && <small>Transaction reference unavailable</small>}
    </div>
  );
}
