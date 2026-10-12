from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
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
    settings = get_settings()
    if not settings.fez_auto_submit_enabled:
        return None
    if not _is_eligible_fez_locker_operation(operation):
        return None
    return submit_fez_locker_order(db, order_operation_id=operation.id, actor_ref=actor_ref, commit=commit)


def submit_fez_locker_order(db: Session, *, order_operation_id: UUID, actor_ref: str, commit: bool = True) -> FezLockerSubmissionResult:
    operation = db.get(OrderOperation, order_operation_id)
    if operation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order operation not found")
    _assert_eligible_operation(operation)

    submission = _get_or_create_submission(db, operation=operation, actor_ref=actor_ref)
    if submission.submission_status == "succeeded" and submission.provider_reference:
        return _result_from_submission(submission, status_value="already_submitted")

    rule = _approved_fez_locker_rule(db, operation)
    if rule is None or not rule.provider_location_id:
        failure = "approved FEZ locker mapping is missing a provider lockerID"
        _mark_submission_failed(db, submission, failure_reason=failure, commit=commit)
        return _result_from_submission(submission)

    settings = get_settings()
    config_error = _settings_error(settings)
    if config_error is not None:
        _mark_submission_failed(db, submission, failure_reason=config_error, provider_location_id=rule.provider_location_id, commit=commit)
        return _result_from_submission(submission)

    lines = _operation_lines(db, operation.id)
    payload = [_build_fez_order_payload(operation, lines=lines, rule=rule)]
    submission.provider_location_id = rule.provider_location_id
    submission.request_payload_json = payload
    submission.attempt_count += 1
    submission.last_attempted_at = datetime.now(UTC)
    db.flush()

    try:
        auth = _authenticate(settings)
        body = _submit_order(settings, auth=auth, payload=payload)
    except FezApiError as exc:
        _mark_submission_failed(
            db,
            submission,
            failure_reason=str(exc),
            commit=commit,
            provider_location_id=rule.provider_location_id,
        )
        return _result_from_submission(submission)

    unique_id = payload[0]["uniqueID"]
    provider_reference = _extract_provider_reference(body, unique_id=unique_id)
    submission.submission_status = "succeeded"
    submission.provider_reference = provider_reference
    submission.provider_location_id = rule.provider_location_id
    submission.response_payload_json = body
    submission.failure_reason = None
    _record_submission_event(
        db,
        operation,
        event_type="fez_locker_submitted",
        actor_ref=actor_ref,
        note=f"Submitted to FEZ locker {rule.provider_location_id}."
        + (f" Ref: {provider_reference}" if provider_reference else ""),
    )
    if commit:
        db.commit()
    return _result_from_submission(submission)


def ingest_fez_status_update(db: Session, *, payload: dict[str, Any], actor_ref: str = "fez_webhook") -> FezLockerSubmissionResult:
    provider_reference = _first_text(payload, "orderNo", "order_no", "orderRef", "order_ref", "trackingNo", "tracking_no")
    unique_id = _first_text(payload, "uniqueID", "unique_id", "reference", "orderReference", "order_reference")
    operation = _find_operation_for_fez_status(db, provider_reference=provider_reference, unique_id=unique_id)
    if operation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="FEZ order reference does not map to a Cart Titan operation")

    submission = _find_submission_for_operation(db, operation.id)
    provider_status = _first_text(payload, "status", "orderStatus", "order_status", "deliveryStatus", "delivery_status") or "unknown"
    normalized_status = _normalize_fez_status(provider_status)
    if submission is not None:
        submission.response_payload_json = payload
        if provider_reference and not submission.provider_reference:
            submission.provider_reference = provider_reference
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
    if not _is_eligible_fez_locker_operation(operation):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="order is not an approved Abuja FEZ locker order")
    if operation.payment_state != "cleared" or not operation.is_actionable:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="order must be paid and actionable before FEZ submission")


def _is_eligible_fez_locker_operation(operation: OrderOperation) -> bool:
    return (
        operation.route_code == ABUJA_FEZ_ROUTE_CODE
        and operation.pickup_location_code in APPROVED_ABUJA_FEZ_LOCKER_CODES
        and operation.current_status != "needs_reconciliation"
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


def _mark_submission_failed(
    db: Session,
    submission: ProviderOrderSubmission,
    *,
    failure_reason: str,
    provider_location_id: str | None = None,
    commit: bool = True,
) -> None:
    submission.submission_status = "failed"
    submission.failure_reason = failure_reason
    submission.provider_location_id = provider_location_id or submission.provider_location_id
    submission.last_attempted_at = datetime.now(UTC)
    _record_submission_event(
        db,
        db.get(OrderOperation, submission.order_operation_id),
        event_type="fez_locker_submission_failed",
        actor_ref=submission.submitted_by,
        note=failure_reason,
    )
    if commit:
        db.commit()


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
    db.add(
        FulfillmentEvent(
            order_operation_id=operation.id,
            event_type="fez_locker_pickup_completed",
            from_status=previous_status,
            to_status="pickup_completed",
            actor_type="system",
            actor_ref=actor_ref,
            note="FEZ confirmed customer locker pickup.",
        )
    )
