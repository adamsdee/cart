"""Finance's explicit documentary confirmation, separate from approval and fulfilment."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import hashlib
from pathlib import PurePath

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from app.models import ResolutionFinancialReceipt
from app.services import stock_resolutions as stock
from app.services.stock_decisions import money

MAX_RECEIPT_BYTES = 5 * 1024 * 1024


def receipt_for_case(db, case):
    return db.scalar(select(ResolutionFinancialReceipt).where(ResolutionFinancialReceipt.resolution_case_id == case.id))


def summary(receipt):
    if receipt is None:
        return None
    return {"id": str(receipt.id), "decision_hash": receipt.decision_hash,
        "source": "finance_manual", "purpose":receipt.purpose, "bank_name": receipt.bank_name, "reference": receipt.transaction_reference,
        "amount": str(money(receipt.amount)), "currency": receipt.currency,
        "paid_at": receipt.paid_at.replace(tzinfo=receipt.paid_at.tzinfo or UTC).isoformat(), "confirmed_by": receipt.confirmed_by,
        "confirmed_at": receipt.created_at.replace(tzinfo=receipt.created_at.tzinfo or UTC).isoformat(), "receipt_sha256": receipt.file_sha256,
        **({"odoo_journal": receipt.odoo_journal_json} if receipt.odoo_journal_json else {})}


def _content_type(payload):
    if payload.startswith(b"%PDF-"):
        return "application/pdf"
    if payload.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if payload.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if payload.startswith(b"RIFF") and payload[8:12] == b"WEBP":
        return "image/webp"
    raise HTTPException(415, "Attach a PDF, JPG, PNG or WEBP transfer receipt")


def _available_journal(order, purpose, journal_id, *, native):
    from app.services import resolution_gateway
    available = resolution_gateway.financial_journals(order, purpose)
    matches = [row for row in available.get("items", []) if row.get("id") == journal_id
               and row.get("purpose") == purpose and row.get("currency") == order.currency_code
               and row.get("company_id") == available.get("company_id")]
    if len(matches) != 1 or native and available.get("test_adapter") is not False:
        raise HTTPException(409, "Choose an available business journal for this company, currency and transfer direction")
    return matches[0]


def _same_journal(first, second):
    return all(first.get(key) == second.get(key) for key in ("id", "company_id", "currency", "purpose"))


def select_existing_journal(db, order_id, receipt_id, *, actor, journal_id, decision_hash):
    order = stock.order_for_update(db, order_id)
    case = stock.active_case(db, order_id)
    row = receipt_for_case(db, case) if case else None
    if not row or row.id != receipt_id or row.decision_hash != decision_hash:
        raise HTTPException(409, "Select the journal for this case's existing transfer receipt")
    native = case.decision_json.get("native_preview", {}).get("test_adapter") is False
    selected = _available_journal(order, row.purpose, journal_id, native=native)
    if row.odoo_journal_json:
        if not _same_journal(row.odoo_journal_json, selected):
            raise HTTPException(409, "The transfer is already bound to its original business journal")
        return case
    row.odoo_journal_json = selected
    stock.event(db, case, order, "financial_journal_selected", actor,
                "Finance selected the native business account for the existing transfer receipt.")
    db.commit()
    return case


def confirm_paid(db, order_id, *, actor, bank_name, reference, amount, currency, paid_at, decision_hash,
                 confirmed, file_name, payload, purpose="refund", journal_id=None):
    if purpose not in {"refund","additional_payment"}:raise HTTPException(422,"Unsupported financial purpose")
    description="refund" if purpose=="refund" else "additional customer payment"
    order = stock.order_for_update(db, order_id)
    case = stock.active_case(db, order_id)
    if not case or not case.decision_json or not case.approved_by_actor_ref or not case.approved_at:
        raise HTTPException(409, f"Finance must approve the customer decision before confirming the {description}")
    decision = case.decision_json
    if case.current_status not in {'approved','pending','awaiting_refund','awaiting_payment','needs_review'} or decision['decision_hash']!=decision_hash:
        raise HTTPException(409,f"Review the current approved decision before confirming its {description}")
    due = money(decision["refund_due" if purpose=="refund" else "additional_payment_due"])
    if confirmed is not True:
        raise HTTPException(422, f"Confirm that Finance checked the receipt and the {description} was completed")
    if due <= 0 or money(amount) != due or currency != order.currency_code:
        raise HTTPException(409, f"The transfer must match this decision's exact {description} amount and currency")
    if not paid_at.tzinfo or paid_at > datetime.now(UTC) + timedelta(minutes=5):
        raise HTTPException(422, "Use the actual transfer date and time, including its time zone")
    placed=order.placed_at
    if placed and paid_at < placed.replace(tzinfo=placed.tzinfo or UTC):
        raise HTTPException(422, "The transfer cannot predate the customer's order")
    bank, reference = bank_name.strip(), reference.strip()
    if not 2 <= len(bank) <= 120 or not 3 <= len(reference) <= 255:
        raise HTTPException(422, "Record the bank and transfer reference shown on the receipt")
    if not payload or len(payload) > MAX_RECEIPT_BYTES:
        raise HTTPException(413, "Attach a transfer receipt up to 5 MB")
    content_type = _content_type(payload)
    digest = hashlib.sha256(payload).hexdigest()
    identity = hashlib.sha256((" ".join(bank.casefold().split()) + "\n" + "".join(reference.casefold().split())).encode()).hexdigest()
    existing = receipt_for_case(db, case)
    journal = None
    native = decision.get("native_preview", {}).get("test_adapter") is False
    if journal_id is not None:
        journal = _available_journal(order, purpose, journal_id, native=native)
    elif native and not (existing and existing.odoo_journal_json):
        raise HTTPException(409, "Finance must choose the actual Odoo business journal for this transfer")
    if existing:
        if (existing.purpose==purpose and existing.decision_hash == decision["decision_hash"] and existing.transaction_identity == identity
                and existing.file_sha256 == digest and money(existing.amount) == due):
            if journal and existing.odoo_journal_json and not _same_journal(existing.odoo_journal_json, journal):
                raise HTTPException(409, "The transfer is already bound to its original business journal")
            if journal and existing.odoo_journal_json is None:
                existing.odoo_journal_json = journal
                stock.event(db, case, order, "financial_journal_selected", actor,
                            "Finance selected the native business account for the existing transfer receipt.")
                db.commit()
            return case  # Lost acknowledgement; the original actor/time remain authoritative.
        raise HTTPException(409, "A financial transfer was already recorded; keep its original evidence")
    duplicate = db.scalar(select(ResolutionFinancialReceipt.id).where(or_(
        ResolutionFinancialReceipt.transaction_identity == identity, ResolutionFinancialReceipt.file_sha256 == digest)))
    if duplicate:
        raise HTTPException(409, "This transfer or receipt is already recorded against another resolution")
    row = ResolutionFinancialReceipt(resolution_case_id=case.id, decision_hash=decision["decision_hash"], purpose=purpose,
        bank_name=bank, transaction_reference=reference, transaction_identity=identity, amount=due,
        currency=currency, paid_at=paid_at, confirmed_by=actor, file_name=PurePath(file_name).name[:255] or "financial-receipt",
        content_type=content_type, file_sha256=digest, file_payload=payload, odoo_journal_json=journal)
    db.add(row)
    stock.event(db, case, order, "refund_paid_confirmed_by_finance" if purpose=="refund" else "additional_payment_received_confirmed_by_finance", actor,
        "Finance confirmed the refund was paid after checking the transfer receipt. Bank evidence is retained privately in Finance." if purpose=="refund" else
        "Finance confirmed the additional customer payment was received after checking the transfer receipt. Evidence is retained privately in Finance.")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "This transfer or receipt was already recorded; check its original case") from exc
    # Payment evidence does not close a case or resume picking. Native changes
    # and the matching execution acknowledgement remain separate requirements.
    return case


def payment_matches(db, case, payment, *, purpose="refund"):
    prefix="refund" if purpose=="refund" else "additional_payment"
    row = receipt_for_case(db, case)
    return bool(row and row.purpose==purpose and row.decision_hash == case.decision_json["decision_hash"]
        and payment.get(prefix+"_confirmation_source") == "finance_manual"
        and payment.get(prefix+"_evidence_id") == str(row.id)
        and payment.get(prefix+"_reference") == row.transaction_reference
        and payment.get(prefix+"_receipt_sha256") == row.file_sha256
        and money(payment.get(prefix+"_amount")) == money(row.amount))
