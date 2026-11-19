"""Refund facts are independent of physical fulfilment and case approval."""
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import select

from app.models import FulfillmentEvent, OrderOperation, ResolutionCase, ResolutionEvent


LEGACY_OUTCOMES = {"closed", "refunded_complete"}
PHYSICAL_OUTCOMES = {"delivered", "pickup_completed", "cancelled_complete", "returned_complete"}


def amount(value):
    try:
        result = Decimal(str(value))
        return result.quantize(Decimal(".01")) if result.is_finite() and result >= 0 else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def can_review_refunds(auth):
    # Operational exception/refund-initiation permissions alone do not confer
    # access to Finance's financial review evidence.
    return "payment_verification.review" in auth.permissions


def additional_payment_summary(context):
    confirmed=Decimal('0');pending=Decimal('0');seen=set();sources=set()
    for case in context.resolutions:
        decision=case.decision_json or {};due=amount(decision.get('additional_payment_due')) or Decimal('0')
        if due<=0:continue
        paid=Decimal('0')
        document=next((row for row in getattr(context,'financial_receipts',[]) if row.resolution_case_id==case.id
            and row.purpose=='additional_payment' and row.decision_hash==decision.get('decision_hash')
            and row.currency==context.operation.currency_code and amount(row.amount)==due and row.confirmed_by),None)
        if document:
            key=('finance_manual',str(document.id));paid=due;sources.add('finance_manual')
            if key not in seen:confirmed+=due;seen.add(key)
        else:
            for effect in context.resolution_effects:
                if effect.resolution_case_id!=case.id or effect.effect_type!='stock_resolution' or effect.effect_status!='completed':continue
                result=effect.response_payload_json or {};payment=result.get('payment') or {}
                if (result.get('decision_hash')==decision.get('decision_hash') and result.get('execution_id')==str(effect.id)
                    and result.get('currency')==context.operation.currency_code and payment.get('additional_payment_verified') is True
                    and payment.get('additional_payment_reference') and amount(payment.get('additional_payment_amount'))==due):
                    key=(effect.target_system,payment['additional_payment_reference']);paid=due
                    if key not in seen:confirmed+=due;seen.add(key)
                    sources.add('local_test' if result.get('test_adapter') is True else 'provider_verified')
        if case.current_status!='rejected':pending+=max(Decimal('0'),due-paid)
    state='pending' if pending else 'received' if confirmed else 'none'
    label='Additional payment pending' if pending else 'Additional payment received' if confirmed else 'No additional payment'
    if sources=={'finance_manual'} and not pending:label+=' · Finance confirmed'
    return {'status':state,'label':label,'confirmed_amount':str(confirmed),'pending_amount':str(pending),
        'currency':context.operation.currency_code,'confirmation_sources':sorted(sources)}


def refund_summary(context):
    order = context.operation
    additional=additional_payment_summary(context)
    confirmed = Decimal("0")
    pending = Decimal("0")
    seen = set()
    uncertain = False
    pending_unknown = False
    original_totals = []
    confirmation_sources=set()
    effects = context.resolution_effects
    for case in context.resolutions:
        decision = case.decision_json or {}
        original = amount(decision.get("original_total"))
        if original is not None:
            original_totals.append(original)
        due = amount(decision.get("refund_due")) or Decimal("0")
        case_confirmed = Decimal("0")
        manual=next((receipt for receipt in getattr(context,'financial_receipts',[]) if receipt.resolution_case_id==case.id
            and receipt.purpose=='refund' and receipt.decision_hash==decision.get('decision_hash') and receipt.currency==order.currency_code
            and amount(receipt.amount)==due and due>0 and receipt.confirmed_by),None)
        if manual:
            key=('finance_manual',str(manual.id))
            if key not in seen:
                confirmed+=due;seen.add(key)
            case_confirmed=due;confirmation_sources.add('finance_manual')
        for effect in effects:
            if effect.resolution_case_id != case.id:
                continue
            result = effect.response_payload_json or {}
            payment = result.get("payment") or {}
            refunded = amount(payment.get("refund_amount"))
            reference = payment.get("refund_reference")
            documentary=(effect.request_payload_json or {}).get("financial_confirmation") or {}
            finance_confirmed=bool(payment.get("refund_confirmation_source")=="finance_manual"
                and documentary.get("source")=="finance_manual" and documentary.get("confirmed_by")
                and documentary.get("decision_hash")==decision.get("decision_hash")
                and documentary.get("id")==payment.get("refund_evidence_id")
                and documentary.get("receipt_sha256")==payment.get("refund_receipt_sha256")
                and documentary.get("reference")==reference and amount(documentary.get("amount"))==due)
            verified = (
                effect.effect_type == "stock_resolution" and effect.effect_status == "completed"
                and result.get("decision_hash") == decision.get("decision_hash")
                and result.get("execution_id") == str(effect.id)
                and result.get("currency") == order.currency_code
                and (finance_confirmed or payment.get("refund_verified") is True) and reference
                and refunded is not None and refunded == due and refunded > 0
            )
            if verified:
                if manual:
                    if not finance_confirmed or payment.get('refund_evidence_id')!=str(manual.id):uncertain=True
                    continue  # The same case's documented transfer is already counted.
                key = (effect.target_system, str(reference))
                if key not in seen:
                    seen.add(key)
                    confirmed += refunded
                    confirmation_sources.add('finance_manual' if finance_confirmed else 'provider_verified')
                case_confirmed = max(case_confirmed, refunded)
            elif effect.effect_type in {"refund", "payment_reversal"}:
                uncertain = True  # Old manual effects have no verified amount.
        if case.current_status != "rejected":
            pending += max(Decimal("0"), due - case_confirmed)
        if case.financial_effect_mode in {"refund_required", "partial_refund", "full_refund"} and not decision:
            uncertain = True
            has_recorded_refund = any(effect.resolution_case_id == case.id and effect.effect_type in {"refund", "payment_reversal"}
                                      for effect in effects)
            if case.current_status not in {"closed", "rejected"} and not has_recorded_refund:
                pending_unknown = True
    captured = [amount(row.amount_captured) for row in context.payment_snapshots]
    captured = [value for value in captured if value is not None]
    # Payment snapshots may repeat the same capture; never sum snapshots.
    original_paid = max([*captured, *original_totals], default=None)
    if amount(additional['confirmed_amount']):
        # Later order totals can already include top-ups. Start from the first
        # immutable agreement, then add each documented received transfer once.
        first=sorted((case for case in context.resolutions if amount((case.decision_json or {}).get('original_total')) is not None),
            key=lambda case:(case.created_at.replace(tzinfo=case.created_at.tzinfo or UTC),str(case.id)))
        base=amount(first[0].decision_json['original_total']) if first else max(captured,default=None)
        original_paid=base+amount(additional['confirmed_amount']) if base is not None else None
    source = order.refund_source_snapshot or {}
    reported = bool(source) or order.current_status == "refunded_complete"
    if pending > 0 or pending_unknown:
        state, label = "pending", "Refund pending — amount needs review" if pending_unknown else "Refund pending"
    elif confirmed > 0 and original_paid is not None and confirmed == original_paid:
        state, label = "fully_refunded", "Fully refunded"
    elif confirmed > 0 and original_paid is not None and confirmed < original_paid:
        state, label = "partially_refunded", "Partially refunded"
    elif confirmed > 0:
        state, label = "needs_review", "Refund amount needs review"
    elif reported or uncertain:
        state, label = "reported", "Refund reported — confirmation needed"
    else:
        state, label = "none", "No refund recorded"
    requires_review = uncertain or state in {"reported", "needs_review"} or (reported and state != "fully_refunded")
    if requires_review and state in {"partially_refunded", "fully_refunded"}:
        label += " — additional confirmation needed"
    elif confirmation_sources=={'finance_manual'} and state in {'partially_refunded','fully_refunded'}:
        label+=' · Finance confirmed'
    return {"status": state, "label": label, "currency": order.currency_code,
            "confirmed_amount": str(confirmed), "pending_amount": str(pending),
            "source_reported": reported, "requires_review": requires_review,"confirmation_sources":sorted(confirmation_sources),
            "additional_payment":additional}


def ensure_review_case(db, order, *, reason, note):
    case = db.scalar(select(ResolutionCase).where(
        ResolutionCase.order_operation_id == order.id,
        ResolutionCase.request_reason_code == reason,
        ResolutionCase.current_status.notin_(("closed", "rejected")),
    ).limit(1))
    if case is None:
        case = ResolutionCase(order_operation_id=order.id, resolution_type="refund_review",
            resolution_stage="review", current_status="needs_review", request_source="system",
            request_channel="system", request_reason_code=reason, request_reason_note=note,
            requires_approval=True)
        db.add(case)
        db.flush()
        db.add(ResolutionEvent(resolution_case_id=case.id, event_type="review_required",
            event_note=note, actor_ref="order_outcome_review", event_source="internal"))
    return case


def observe_source_refund(db, order, payload, envelope, occurred_at):
    status = str(payload.get("source_order_status") or payload.get("order_status") or "").lower().strip()
    if status != "refunded":
        return False
    source = str(envelope.get("source_system") or "unknown")
    previous = order.refund_source_snapshot or {}
    modified = payload.get("source_modified_at") or payload.get("occurred_at") or envelope.get("occurred_at")
    snapshot = {"source": source, "reported_status": status, "source_modified_at": str(modified or ""),
                "confirmation": "source_reported_only"}
    if previous.get("source_modified_at") and modified:
        try:
            old = datetime.fromisoformat(previous["source_modified_at"].replace("Z", "+00:00"))
            new = datetime.fromisoformat(str(modified).replace("Z", "+00:00"))
            if new.replace(tzinfo=new.tzinfo or UTC) < old.replace(tzinfo=old.tzinfo or UTC):
                return False
        except ValueError:
            return False  # An unusable source revision cannot replace known evidence.
    changed = previous != snapshot
    if changed:
        order.refund_source_snapshot = snapshot
        db.add(FulfillmentEvent(order_operation_id=order.id, event_type="source_refund_reported",
            from_status=order.current_status,
            to_status=order.current_status if order.current_status in PHYSICAL_OUTCOMES | LEGACY_OUTCOMES else "needs_resolution", actor_type="system",
            actor_ref="ymir_ingest", note=f"{source} reports a refund; physical fulfilment history retained. Financial confirmation requires review.",
            occurred_at=occurred_at or datetime.now(UTC)))
    if order.current_status not in PHYSICAL_OUTCOMES:
        ensure_review_case(db, order, reason="source_refund_fulfilment_review",
            note="The source reports a refund. Confirm the customer decision and physical order outcome before resuming fulfilment.")
        if order.current_status not in LEGACY_OUTCOMES:
            order.current_status = "needs_resolution"
        order.is_actionable = False
    return changed


def physical_outcome(db, order):
    """Recover only recorded physical/cancellation outcomes, never from money."""
    events = list(db.scalars(select(FulfillmentEvent).where(
        FulfillmentEvent.order_operation_id == order.id).order_by(FulfillmentEvent.occurred_at.desc())))
    from app.services.fulfillment_attempts import current_events
    for event in current_events(order, events):
        if event.event_type in {"provider_status_updated", "pickup_completed", "returned_parcel_received", "stock_resolution_applied"}:
            if event.to_status in PHYSICAL_OUTCOMES:
                return event.to_status
        if event.event_type == "resolution_case_opened" and event.from_status in PHYSICAL_OUTCOMES:
            return event.from_status
        if event.event_type == "source_terminal_status_applied" and event.to_status == "cancelled_complete":
            return "cancelled_complete"
    return None


def review_legacy_outcomes(db, *, apply=False):
    query = select(OrderOperation).where(OrderOperation.current_status.in_(LEGACY_OUTCOMES))
    rows = list(db.scalars(query.with_for_update() if apply else query))
    report = []
    for order in rows:
        outcome = physical_outcome(db, order)
        report.append({"id": str(order.id), "reference": order.external_order_ref,
            "original_status": order.current_status, "outcome": outcome or "needs_review"})
        if not apply:
            continue
        original = order.current_status
        if original == "refunded_complete" and not order.refund_source_snapshot:
            order.refund_source_snapshot = {"source": "legacy", "reported_status": "refunded", "confirmation": "source_reported_only"}
        if outcome:
            order.current_status = outcome
        else:
            ensure_review_case(db, order, reason="legacy_outcome_review",
                note=f"Historical {original} does not establish physical fulfilment. Review the original evidence.")
            order.current_status = "needs_resolution"
        order.is_actionable = False
        db.add(FulfillmentEvent(order_operation_id=order.id, event_type="legacy_outcome_reviewed",
            from_status=original, to_status=order.current_status, actor_type="system", actor_ref="legacy_outcome_review",
            note="Evidence-based local review; original outcome preserved in this audit event."))
    return report
