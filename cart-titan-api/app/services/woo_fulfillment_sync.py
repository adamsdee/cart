"""Reflect committed physical milestones without holding floor-work locks over HTTP."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4
import httpx
from fastapi import HTTPException
from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session
from app.config import get_settings
from app.models.operations import FulfillmentEvent, OrderOperation, WooFulfillmentSync
from app.services.order_customer_comms import derive_ymir_order_source_ref


def enqueue_milestone(
    db: Session, operation: OrderOperation, event: FulfillmentEvent
) -> None:
    if operation.storefront_code != "woocommerce":
        return
    target = None
    if event.event_type == "handover_recorded" and event.to_status == "in_progress":
        target = "shipped"
    if event.event_type in {
        "provider_status_updated",
        "pickup_completed",
        "fez_locker_pickup_completed",
    } and event.to_status in {"delivered", "pickup_completed"}:
        target = "completed"
    if not target:
        return
    row = db.get(WooFulfillmentSync, operation.id)
    if row and (row.target_status == "completed" or row.target_status == target):
        return
    db.flush()
    if not row:
        row = WooFulfillmentSync(
            order_operation_id=operation.id, event_id=event.id, target_status=target
        )
        db.add(row)
    else:
        row.event_id, row.target_status = event.id, target
        row.status, row.attempt_count = "pending", 0
        row.next_attempt_at = datetime.now(UTC)
        row.lease_token = row.lease_expires_at = row.acknowledged_at = (
            row.last_error
        ) = None
    db.flush()


def deliver_pending_milestones(db: Session, *, limit: int = 1) -> int:
    settings = get_settings()
    if not settings.woo_fulfillment_sync_enabled:
        return 0
    accepted = 0
    for _ in range(limit):
        now = datetime.now(UTC)
        row = db.scalar(
            select(WooFulfillmentSync)
            .where(
                or_(
                    and_(
                        WooFulfillmentSync.status.in_(["pending", "retrying"]),
                        WooFulfillmentSync.next_attempt_at <= now,
                    ),
                    and_(
                        WooFulfillmentSync.status == "sending",
                        WooFulfillmentSync.lease_expires_at <= now,
                    ),
                )
            )
            .order_by(WooFulfillmentSync.next_attempt_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if row is None:
            db.rollback()
            break
        op = db.get(OrderOperation, row.order_operation_id)
        if op.current_status in {
            "returned_complete",
            "cancelled_complete",
            "refunded_complete",
            "closed",
        }:
            row.status, row.last_error = (
                "needs_attention",
                "This parcel was returned, cancelled, refunded or closed before Woo acknowledged it. Review the source status.",
            )
            db.commit()
            continue
        source_ref = derive_ymir_order_source_ref(op)
        token = uuid4().hex
        row.status, row.lease_token = "sending", token
        row.lease_expires_at = now + timedelta(
            seconds=max(60, 4 * settings.ymir_request_timeout_seconds + 30)
        )
        row.attempt_count += 1
        oid, event_id, attempts = (
            row.order_operation_id,
            row.event_id,
            row.attempt_count,
        )
        payload = {
            "event_id": str(event_id),
            "target_status": row.target_status,
            "expected_total": str(op.order_total_amount),
            "expected_currency": op.currency_code,
        }
        db.commit()
        outcome, error = (
            "retrying",
            "Woo has not acknowledged this milestone. Physical work is saved; synchronization will retry.",
        )
        try:
            if (
                not settings.ymir_admin_base_url
                or not settings.ymir_api_token
                or not source_ref
            ):
                raise ValueError("Missing source bridge")
            response = httpx.post(
                f"{settings.ymir_admin_base_url.rstrip('/')}/internal/orders/{source_ref}/fulfillment",
                json=payload,
                headers={"Authorization": f"Bearer {settings.ymir_api_token}"},
                timeout=settings.ymir_request_timeout_seconds,
            )
            if response.status_code == 409:
                outcome, error = (
                    "needs_attention",
                    "Woo payment, amount or status conflicts with Cart. Review the source before retrying.",
                )
            elif (
                response.is_success
                and isinstance(response.json(), dict)
                and response.json().get("status") == "updated"
            ):
                outcome, error = "updated", None
        except (httpx.HTTPError, ValueError):
            pass  # Durable intent and visible error retain the failure for the next bounded attempt.
        done = datetime.now(UTC)
        result = db.execute(
            update(WooFulfillmentSync)
            .where(
                WooFulfillmentSync.order_operation_id == oid,
                WooFulfillmentSync.event_id == event_id,
                WooFulfillmentSync.lease_token == token,
            )
            .values(
                status=outcome,
                last_error=error,
                acknowledged_at=done if outcome == "updated" else None,
                next_attempt_at=done
                + timedelta(seconds=min(300, 5 * 2 ** min(attempts, 6))),
                lease_token=None,
                lease_expires_at=None,
            )
        )
        db.commit()
        accepted += int(outcome == "updated" and bool(result.rowcount))
    return accepted


def sync_summary(db: Session, order_id) -> dict | None:
    row = db.get(WooFulfillmentSync, order_id)
    return (
        {
            "target_status": row.target_status,
            "status": row.status,
            "attempt_count": row.attempt_count,
            "last_error": row.last_error,
            "acknowledged_at": row.acknowledged_at,
        }
        if row
        else None
    )


def retry_sync(db: Session, order_id) -> None:
    row = db.scalar(
        select(WooFulfillmentSync)
        .where(WooFulfillmentSync.order_operation_id == order_id)
        .with_for_update()
    )
    if row is None or row.status not in {"needs_attention", "retrying"}:
        raise HTTPException(409, "There is no failed Woo milestone to retry")
    row.status, row.next_attempt_at, row.last_error = "pending", datetime.now(UTC), None
    db.commit()
