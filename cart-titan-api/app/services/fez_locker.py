from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
import re
from uuid import UUID, uuid4

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.domain.workflow import TERMINAL_ORDER_STATUSES
from app.models.operations import (
    FulfillmentEvent,
    FulfillmentLogicRule,
    FulfillmentRoute,
    OrderOperation,
    OrderOperationLine,
    ProviderOrderSubmission,
)

ABUJA_FEZ_ROUTE_CODE = "abuja_fez_locker_pickup"
FEZ_PROVIDER_CODE = "fez"
APPROVED_ABUJA_FEZ_LOCKER_CODES = frozenset({"abuja_apo_ap_locker", "abuja_maitama_ap_locker"})


@dataclass(frozen=True)
class FezLockerSubmissionResult:
    status: str
    submission_id: UUID | None
    order_operation_id: UUID
    provider_code: str
    provider_reference: str | None = None
    provider_location_id: str | None = None
    failure_reason: str | None = None


def auto_submit_fez_locker_order(db: Session, *, operation: OrderOperation, actor_ref: str, commit: bool = True) -> FezLockerSubmissionResult | None:
    # The business action owns the commit. No provider HTTP in its transaction.
    if not get_settings().fez_auto_submit_enabled or not _is_eligible_fez_locker_operation(operation):
        return None
    if not operation.is_actionable or operation.payment_state != "cleared":
        return None
    return _enqueue_booking(db, order_operation_id=operation.id, actor_ref=actor_ref)


def _enqueue_booking(db: Session, *, order_operation_id: UUID, actor_ref: str) -> FezLockerSubmissionResult:
    # Every entry point locks the order first, then accesses its one submission.
    operation = db.scalar(select(OrderOperation).where(OrderOperation.id == order_operation_id).with_for_update())
    if operation is None:
        raise HTTPException(status_code=404, detail="order operation not found")
    _assert_eligible_operation(operation)
    submission = _get_or_create_submission(db, operation=operation, actor_ref=actor_ref)
    if submission.provider_reference:
        return _result_from_submission(submission, status_value="already_submitted")
    if submission.submission_status == "blocked":
        # No order POST was made. A deliberate later trigger can recheck prerequisites.
        submission.submission_status = "pending"
        submission.failure_reason = None
    return _result_from_submission(submission)


def submit_fez_locker_order(db: Session, *, order_operation_id: UUID, actor_ref: str, commit: bool = True) -> FezLockerSubmissionResult:
    result = _enqueue_booking(db, order_operation_id=order_operation_id, actor_ref=actor_ref)
    if not commit:
        return result
    db.commit()
    # Preserve the manual API's response when it can finish now, using the same
    # committed intent and executor as QC and Woo completion.
    if result.status == "pending":
        deliver_pending_fez_bookings(db, limit=1, submission_id=result.submission_id)
        db.expire_all()
        return _result_from_submission(db.get(ProviderOrderSubmission, result.submission_id))
    return result


def deliver_pending_fez_bookings(db: Session, *, limit: int = 20, submission_id: UUID | None = None) -> int:
    processed = 0
    now = datetime.now(UTC)
    # Lost responses and crashed senders are uncertain, never automatic retries.
    db.execute(update(ProviderOrderSubmission).where(
        ProviderOrderSubmission.provider_code == FEZ_PROVIDER_CODE,
        ProviderOrderSubmission.submission_status == "submitting",
        ProviderOrderSubmission.execution_deadline <= now,
    ).values(submission_status="unknown", execution_token=None, execution_deadline=None,
             failure_reason="Booking outcome unknown after an interrupted request. Check FEZ before any new booking."))
    db.commit()
    for _ in range(limit):
        query = select(ProviderOrderSubmission.id, ProviderOrderSubmission.order_operation_id).where(
            ProviderOrderSubmission.provider_code == FEZ_PROVIDER_CODE,
            ProviderOrderSubmission.submission_status == "pending",
        ).order_by(ProviderOrderSubmission.submitted_at, ProviderOrderSubmission.id)
        if submission_id is not None:
            query = query.where(ProviderOrderSubmission.id == submission_id)
        candidate = db.execute(query.limit(1)).first()
        if candidate is None:
            db.rollback()
            break
        operation = db.scalar(select(OrderOperation).where(OrderOperation.id == candidate.order_operation_id).with_for_update(skip_locked=True).execution_options(populate_existing=True))
        row = db.scalar(select(ProviderOrderSubmission).where(ProviderOrderSubmission.id == candidate.id).with_for_update(skip_locked=True).execution_options(populate_existing=True)) if operation else None
        if row is None or row.submission_status != "pending":
            db.rollback()
            break
        settings = get_settings()
        rule = _approved_fez_locker_rule(db, operation)
        lines = _operation_lines(db, operation.id)
        failure = None
        try:
            _assert_eligible_operation(operation)
        except HTTPException as exc:
            failure = str(exc.detail)
        if not failure and (rule is None or not rule.provider_location_id):
            failure = "Approved FEZ locker mapping is missing a provider lockerID."
        if not failure:
            failure = _settings_error(settings)
        if not failure and (not lines or any(line.quantity_ordered <= 0 or line.line_total_amount < 0 for line in lines)):
            failure = "Valid item quantities and amounts are required before booking."
        if not failure and sum((line.line_total_amount for line in lines), Decimal("0")) <= 0:
            failure = "Free merchandise needs verified FEZ declared-value handling before booking. No price has been invented."
        if row.provider_reference:
            row.submission_status = "succeeded"
            db.commit()
            continue
        if failure:
            row.submission_status = "blocked"
            row.failure_reason = failure
            _record_submission_event(db, operation, event_type="fez_locker_booking_blocked", actor_ref=row.submitted_by, note=failure)
            db.commit()
            processed += 1
            continue
        payload = [_build_fez_order_payload(operation, lines=lines, rule=rule)]
        token = uuid4().hex
        row_id, order_id, actor_ref = row.id, operation.id, row.submitted_by
        row.submission_status = "submitting"
        row.execution_token = token
        row.execution_deadline = datetime.now(UTC) + timedelta(seconds=max(120, 4 * settings.fez_request_timeout_seconds + 30))
        row.request_payload_json = payload
        row.provider_location_id = rule.provider_location_id
        row.attempt_count += 1
        row.last_attempted_at = datetime.now(UTC)
        db.commit()  # Release order and submission locks before network I/O.
        response = None
        reference = None
        try:
            auth = _authenticate(settings)
        except (FezApiError, httpx.RequestError):
            result_status = "blocked"
            failure = "FEZ authentication unavailable; no booking request was sent."
        else:
            # Authentication can be slow. Recheck payment, holds, identity and the
            # claim immediately before the potentially irreversible create call.
            current = db.scalar(select(OrderOperation).where(OrderOperation.id == order_id).with_for_update().execution_options(populate_existing=True))
            active_token = db.scalar(select(ProviderOrderSubmission.execution_token).where(
                ProviderOrderSubmission.id == row_id, ProviderOrderSubmission.submission_status == "submitting"))
            failure = None
            if active_token != token:
                failure = "Booking claim is no longer active; request was not sent."
            else:
                try:
                    _assert_eligible_operation(current)
                except HTTPException as exc:
                    failure = str(exc.detail)
                current_rule = _approved_fez_locker_rule(db, current)
                if not failure and (current_rule is None or [_build_fez_order_payload(current, lines=_operation_lines(db, order_id), rule=current_rule)] != payload):
                    failure = "Order or locker selection changed during authentication; review before sending."
            db.commit()
            if failure:
                result_status = "blocked"
            else:
                try:
                    response = _submit_order(settings, auth=auth, payload=payload)
                    reference = _extract_provider_reference(response, unique_id=payload[0]["uniqueID"])
                    if not reference:
                        raise FezApiError("No booking reference received")
                    result_status, failure = "succeeded", None
                except (FezApiError, httpx.RequestError):
                    result_status = "unknown"
                    failure = "FEZ has not confirmed a booking reference. Check the provider before retrying; a parcel may already exist."
        acknowledged = db.execute(update(ProviderOrderSubmission).where(
            ProviderOrderSubmission.id == row_id,
            ProviderOrderSubmission.submission_status == "submitting",
            ProviderOrderSubmission.execution_token == token,
        ).values(submission_status=result_status, provider_reference=reference,
                 response_payload_json=_safe_booking_receipt(response, reference), failure_reason=failure,
                 execution_token=None, execution_deadline=None))
        if acknowledged.rowcount:
            _record_submission_event(db, db.get(OrderOperation, order_id),
                event_type="fez_locker_submitted" if reference else "fez_locker_booking_" + result_status,
                actor_ref=actor_ref, note=f"FEZ booking confirmed. Ref: {reference}" if reference else failure)
        db.commit()
        processed += 1
    return processed


def _safe_booking_receipt(response: dict | None, reference: str | None) -> dict | None:
    # Carrier responses can contain collection/drop-off codes. Retain no raw payload.
    if response is None:
        return None
    return {"status": response.get("status"), "orderNo": reference}


def reconcile_fez_booking(db: Session, *, order_operation_id: UUID, provider_reference: str, note: str, actor_ref: str) -> FezLockerSubmissionResult:
    """Link an existing receipt only when FEZ confirms the exact Cart order marker."""
    reference = provider_reference.strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", reference) or not note.strip():
        raise HTTPException(status_code=422, detail="a valid FEZ reference and review note are required")
    operation = db.get(OrderOperation, order_operation_id)
    if operation is None or operation.route_code != ABUJA_FEZ_ROUTE_CODE or operation.storefront_code != "woocommerce":
        raise HTTPException(status_code=409, detail="order is not an Abuja FEZ locker order")
    external_ref = operation.external_order_ref
    db.rollback()  # Provider lookup cannot hold an order transaction open.
    settings = get_settings()
    try:
        auth = _authenticate(settings)
        result = httpx.get(f"{settings.fez_api_base_url.rstrip('/')}/orders/{reference}",
            headers={"Authorization": f"Bearer {auth['auth_token']}", "secret-key": auth["secret_key"]},
            timeout=settings.fez_request_timeout_seconds)
        body = _response_body(result)
        if result.status_code >= 400 or body.get("status") != "Success":
            raise FezApiError("Reference not verified")
    except (FezApiError, httpx.RequestError):
        raise HTTPException(status_code=409, detail="FEZ reference could not be verified. No booking was created or changed.")
    details = body.get("orderDetails")
    match = next((item for item in details if isinstance(item, dict) and item.get("orderNo") == reference), None) if isinstance(details, list) else None
    marker = r"Cart Titan order " + re.escape(external_ref) + r"(?![A-Za-z0-9_-])"
    if not match or not (str(match.get("uniqueID") or "") == external_ref or re.search(marker, str(match.get("additionalNote") or ""))):
        raise HTTPException(status_code=409, detail="FEZ does not identify this exact Cart order on that reference. Name or phone matches alone are insufficient.")
    operation = db.scalar(select(OrderOperation).where(OrderOperation.id == order_operation_id).with_for_update())
    existing_ref = db.scalar(select(ProviderOrderSubmission).where(ProviderOrderSubmission.provider_code == FEZ_PROVIDER_CODE, ProviderOrderSubmission.provider_reference == reference))
    if existing_ref is not None and existing_ref.order_operation_id != operation.id:
        raise HTTPException(status_code=409, detail="FEZ reference is already linked to a different order")
    submission = _get_or_create_submission(db, operation=operation, actor_ref=actor_ref)
    if submission.provider_reference and submission.provider_reference != reference:
        raise HTTPException(status_code=409, detail="order already has a different FEZ reference")
    if submission.submission_status == "submitting":
        raise HTTPException(status_code=409, detail="booking request is still in progress; refresh after it finishes")
    submission.provider_reference = reference
    submission.submission_status = "succeeded"
    submission.execution_token = None
    submission.execution_deadline = None
    submission.failure_reason = None
    submission.response_payload_json = {"orderNo": reference, "orderStatus": match.get("orderStatus")}
    _record_submission_event(db, operation, event_type="fez_locker_booking_reconciled", actor_ref=actor_ref,
                             note=f"Verified existing FEZ reference {reference}. {note.strip()}")
    db.commit()
    return _result_from_submission(submission)


def ingest_fez_status_update(db: Session, *, payload: dict[str, Any], actor_ref: str = "fez_webhook") -> FezLockerSubmissionResult:
    provider_reference = _first_text(payload, "orderNo", "order_no", "orderRef", "order_ref", "trackingNo", "tracking_no")
    unique_id = _first_text(payload, "uniqueID", "unique_id", "reference", "orderReference", "order_reference")
    operation = _find_operation_for_fez_status(db, provider_reference=provider_reference, unique_id=unique_id)
    if operation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="FEZ order reference does not map to a Cart Titan operation")

    submission = _find_submission_for_operation(db, operation.id)
    provider_status = _first_text(payload, "orderStatus", "order_status", "deliveryStatus", "delivery_status", "status") or "unknown"
    normalized_status = _normalize_fez_status(provider_status)
    if submission is not None:
        submission.response_payload_json = {"orderStatus": provider_status, "orderNo": provider_reference}
        if provider_reference and not submission.provider_reference:
            submission.provider_reference = provider_reference
            submission.submission_status = "succeeded"
            submission.execution_token = None
            submission.execution_deadline = None
            submission.failure_reason = None
        if normalized_status in {"failed", "cancelled"}:
            submission.submission_status = "failed"
            submission.failure_reason = _first_text(payload, "description", "message", "reason") or provider_status

    note = f"FEZ status {provider_status}."
    if provider_reference:
        note += f" Ref: {provider_reference}."
    _record_submission_event(
        db,
        operation,
        event_type="fez_locker_status_update",
        actor_ref=actor_ref,
        note=note,
    )
    _advance_from_fez_status(db, operation=operation, normalized_status=normalized_status, actor_ref=actor_ref)
    db.commit()

    return FezLockerSubmissionResult(
        status=f"status_update:{normalized_status}",
        submission_id=submission.id if submission is not None else None,
        order_operation_id=operation.id,
        provider_code=FEZ_PROVIDER_CODE,
        provider_reference=provider_reference or (submission.provider_reference if submission is not None else None),
        provider_location_id=submission.provider_location_id if submission is not None else None,
    )


class FezApiError(RuntimeError):
    pass


def _authenticate(settings) -> dict[str, str]:
    response = httpx.post(
        f"{settings.fez_api_base_url.rstrip('/')}/user/authenticate",
        json={"user_id": settings.fez_user_id, "password": settings.fez_password},
        headers={"Content-Type": "application/json"},
        timeout=settings.fez_request_timeout_seconds,
    )
    body = _response_body(response)
    if response.status_code >= 400 or body.get("status") != "Success":
        raise FezApiError(_extract_error_message(body, "FEZ authentication failed."))
    auth_token = str((body.get("authDetails") or {}).get("authToken") or "").strip()
    secret_key = str(settings.fez_secret_key or (body.get("orgDetails") or {}).get("secret-key") or "").strip()
    if not auth_token or not secret_key:
        raise FezApiError("FEZ authentication succeeded but token or secret key is missing.")
    return {"auth_token": auth_token, "secret_key": secret_key}


def _submit_order(settings, *, auth: dict[str, str], payload: list[dict[str, Any]]) -> dict[str, Any]:
    response = httpx.post(
        f"{settings.fez_api_base_url.rstrip('/')}/order",
        json=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {auth['auth_token']}",
            "secret-key": auth["secret_key"],
        },
        timeout=settings.fez_request_timeout_seconds,
    )
    body = _response_body(response)
    if response.status_code >= 400 or body.get("status") != "Success":
        raise FezApiError(_extract_error_message(body, "FEZ order submission failed."))
    return body


def _response_body(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError as exc:
        raise FezApiError("FEZ returned a non-JSON response.") from exc
    return body if isinstance(body, dict) else {}


def _extract_error_message(body: dict[str, Any], fallback: str) -> str:
    for key in ("description", "message", "error"):
        value = body.get(key)
        if value:
            return str(value)
    return fallback


def _extract_provider_reference(body: dict[str, Any], *, unique_id: str) -> str | None:
    order_nos = body.get("orderNos")
    if isinstance(order_nos, dict):
        value = order_nos.get(unique_id)
        if value:
            return str(value)
    for key in ("orderNo", "order_no", "orderRef", "order_ref", "trackingNo", "tracking_no"):
        value = body.get(key)
        if value:
            return str(value)
    return None


def _build_fez_order_payload(
    operation: OrderOperation,
    *,
    lines: list[OrderOperationLine],
    rule: FulfillmentLogicRule,
) -> dict[str, Any]:
    settings = get_settings()
    value = sum((line.line_total_amount or Decimal("0")) for line in lines)
    provider_address = rule.provider_location_address or operation.pickup_location_label or ""
    return {
        "recipientAddress": provider_address,
        "recipientState": "FCT",
        "recipientName": operation.customer_name_snapshot,
        "recipientPhone": _normalize_fez_phone(operation.customer_phone or _phone_like(operation.customer_ref) or ""),
        "recipientEmail": operation.customer_email or _email_like(operation.customer_ref) or "",
        "uniqueID": operation.external_order_ref,
        "BatchID": f"BB-FEZ-CARTTITAN-{datetime.now(UTC):%Y%m%d}",
        "itemDescription": _item_description(lines),
        "additionalDetails": f"Cart Titan order {operation.external_order_ref}",
        "valueOfItem": str(max(value, Decimal("0"))),
        "weight": max(1, int(settings.fez_default_weight)),
        "pickUpState": settings.fez_sender_state,
        "pickUpAddress": settings.fez_sender_address,
        "lockerID": rule.provider_location_id,
        "thirdparty": True,
        "senderName": settings.fez_sender_name,
        "senderAddress": settings.fez_sender_address,
        "senderPhone": _normalize_fez_phone(settings.fez_sender_phone),
        "recipientAlternatePhone": "",
    }


def _item_description(lines: list[OrderOperationLine]) -> str:
    names = [line.product_name_snapshot for line in lines if line.product_name_snapshot]
    return ", ".join(names[:5]) or "BuyBetter order items"


def _phone_like(value: str | None) -> str | None:
    if not value:
        return None
    return value if any(char.isdigit() for char in value) and "@" not in value else None


def _normalize_fez_phone(value: str | None) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    prefix = "+" if text.startswith("+") else ""
    return prefix + "".join(char for char in text if char.isdigit())


def _email_like(value: str | None) -> str | None:
    if not value:
        return None
    return value if "@" in value else None


def _settings_error(settings) -> str | None:
    required = {
        "CART_TITAN_FEZ_API_BASE_URL": settings.fez_api_base_url,
        "CART_TITAN_FEZ_USER_ID": settings.fez_user_id,
        "CART_TITAN_FEZ_PASSWORD": settings.fez_password,
        "CART_TITAN_FEZ_SENDER_NAME": settings.fez_sender_name,
        "CART_TITAN_FEZ_SENDER_PHONE": settings.fez_sender_phone,
        "CART_TITAN_FEZ_SENDER_ADDRESS": settings.fez_sender_address,
    }
    missing = [key for key, value in required.items() if not str(value or "").strip()]
    if missing:
        return "FEZ API settings are incomplete: " + ", ".join(missing)
    return None


def _assert_eligible_operation(operation: OrderOperation) -> None:
    from app.services.operations import _require_actionable
    _require_actionable(operation)
    if not _is_eligible_fez_locker_operation(operation):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="order is not an approved Abuja FEZ locker order")
    if operation.payment_state != "cleared" or not operation.is_actionable:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="order must be paid and actionable before FEZ submission")


def _is_eligible_fez_locker_operation(operation: OrderOperation) -> bool:
    return (
        operation.route_code == ABUJA_FEZ_ROUTE_CODE
        and operation.pickup_location_code in APPROVED_ABUJA_FEZ_LOCKER_CODES
        and operation.current_status not in TERMINAL_ORDER_STATUSES | {"needs_reconciliation"}
        and not operation.reconciliation_block_reasons
    )


def _approved_fez_locker_rule(db: Session, operation: OrderOperation) -> FulfillmentLogicRule | None:
    return db.scalar(
        select(FulfillmentLogicRule)
        .where(FulfillmentLogicRule.provider_code == FEZ_PROVIDER_CODE)
        .where(FulfillmentLogicRule.fulfillment_method_code == "locker_pickup")
        .where(FulfillmentLogicRule.pickup_location_code == operation.pickup_location_code)
        .where(FulfillmentLogicRule.approval_status == "approved")
        .where(FulfillmentLogicRule.is_active.is_(True))
        .order_by(FulfillmentLogicRule.store_code.asc())
    )


def _operation_lines(db: Session, order_operation_id: UUID) -> list[OrderOperationLine]:
    return list(
        db.scalars(
            select(OrderOperationLine)
            .where(OrderOperationLine.order_operation_id == order_operation_id)
            .order_by(OrderOperationLine.created_at.asc())
        )
    )


def _get_or_create_submission(db: Session, *, operation: OrderOperation, actor_ref: str) -> ProviderOrderSubmission:
    idempotency_key = f"fez-locker:{operation.id}"
    existing = db.scalar(select(ProviderOrderSubmission).where(ProviderOrderSubmission.idempotency_key == idempotency_key))
    if existing is not None:
        return existing
    row = ProviderOrderSubmission(
        order_operation_id=operation.id,
        provider_code=FEZ_PROVIDER_CODE,
        idempotency_key=idempotency_key,
        submission_status="pending",
        attempt_count=0,
        submitted_by=actor_ref,
        submitted_at=datetime.now(UTC),
    )
    db.add(row)
    db.flush()
    return row


def _record_submission_event(
    db: Session,
    operation: OrderOperation | None,
    *,
    event_type: str,
    actor_ref: str,
    note: str | None,
) -> None:
    if operation is None:
        return
    operation.latest_operational_event_at = datetime.now(UTC)
    db.add(
        FulfillmentEvent(
            order_operation_id=operation.id,
            event_type=event_type,
            from_status=operation.current_status,
            to_status=operation.current_status,
            actor_type="system",
            actor_ref=actor_ref,
            note=note,
        )
    )


def _result_from_submission(submission: ProviderOrderSubmission, *, status_value: str | None = None) -> FezLockerSubmissionResult:
    return FezLockerSubmissionResult(
        status=status_value or submission.submission_status,
        submission_id=submission.id,
        order_operation_id=submission.order_operation_id,
        provider_code=submission.provider_code,
        provider_reference=submission.provider_reference,
        provider_location_id=submission.provider_location_id,
        failure_reason=submission.failure_reason,
    )


def _find_submission_for_operation(db: Session, order_operation_id: UUID) -> ProviderOrderSubmission | None:
    return db.scalar(
        select(ProviderOrderSubmission)
        .where(ProviderOrderSubmission.order_operation_id == order_operation_id)
        .where(ProviderOrderSubmission.provider_code == FEZ_PROVIDER_CODE)
        .order_by(ProviderOrderSubmission.submitted_at.desc())
    )


def _find_operation_for_fez_status(
    db: Session,
    *,
    provider_reference: str | None,
    unique_id: str | None,
) -> OrderOperation | None:
    if provider_reference:
        submission = db.scalar(
            select(ProviderOrderSubmission)
            .where(ProviderOrderSubmission.provider_code == FEZ_PROVIDER_CODE)
            .where(ProviderOrderSubmission.provider_reference == provider_reference)
        )
        if submission is not None:
            return db.get(OrderOperation, submission.order_operation_id)
    if unique_id:
        return db.scalar(
            select(OrderOperation)
            .where(OrderOperation.external_order_ref == unique_id)
            .where(OrderOperation.route_code == ABUJA_FEZ_ROUTE_CODE)
        )
    return None


def _first_text(payload: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = payload.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return None


def _normalize_fez_status(value: str) -> str:
    normalized = value.strip().lower().replace(" ", "_").replace("-", "_")
    if normalized in {"ready_for_pickup", "arrived_at_locker", "deposited", "locker_deposited"}:
        return "ready_for_pickup"
    if normalized in {"picked_up", "collected", "delivered", "completed"}:
        return "picked_up"
    if normalized in {"failed", "cancelled", "canceled"}:
        return "failed"
    if normalized in {"submitted", "accepted", "pending", "in_transit"}:
        return normalized
    return "unknown"


def _advance_from_fez_status(db: Session, *, operation: OrderOperation, normalized_status: str, actor_ref: str) -> None:
    existing_event_types = {
        row[0]
        for row in db.execute(select(FulfillmentEvent.event_type).where(FulfillmentEvent.order_operation_id == operation.id))
    }
    if normalized_status == "ready_for_pickup" and "locker_deposited" not in existing_event_types:
        _record_submission_event(
            db,
            operation,
            event_type="locker_deposited",
            actor_ref=actor_ref,
            note=f"FEZ confirmed locker deposit for {operation.pickup_location_label or operation.pickup_location_code}.",
        )
    if normalized_status != "picked_up" or operation.current_status not in {"ready", "in_progress"}:
        return
    previous_status = operation.current_status
    operation.current_status = "pickup_completed"
    operation.latest_operational_event_at = datetime.now(UTC)
    event = FulfillmentEvent(
            order_operation_id=operation.id,
            event_type="fez_locker_pickup_completed",
            from_status=previous_status,
            to_status="pickup_completed",
            actor_type="system",
            actor_ref=actor_ref,
            note="FEZ confirmed customer locker pickup.",
        )
    db.add(event)
    db.flush()
    from app.services.woo_fulfillment_sync import enqueue_milestone
    enqueue_milestone(db, operation, event)
    from app.services.shopify_fulfillment_sync import enqueue_milestone as enqueue_shopify_milestone
    enqueue_shopify_milestone(db, operation, event)
    # Verified locker collection owns the same feedback handoff as store collection.
    from app.services.operations import _require_operation_context
    from app.services.order_feedback import request_order_feedback_notification
    from app.services.token_auth import AuthContext
    request_order_feedback_notification(
        db, context=_require_operation_context(db, operation.id),
        route=db.get(FulfillmentRoute, operation.route_code),
        trigger_event_type="pickup_completed",
        auth=AuthContext(user_id=0, email=actor_ref, name="FEZ", provider_code="fez", role_codes=(), permissions=frozenset()),
        provider=None, defer=True,
    )
