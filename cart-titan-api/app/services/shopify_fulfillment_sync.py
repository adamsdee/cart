"""Reflect committed physical milestones without holding floor-work locks over HTTP."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4
import httpx
from fastapi import HTTPException
from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session
from app.config import get_settings
from app.models.operations import FulfillmentEvent, OrderOperation, OrderOperationLine, ShopifyFulfillmentSync
from app.services.order_customer_comms import derive_ymir_order_source_ref


def enqueue_milestone(
    db: Session, operation: OrderOperation, event: FulfillmentEvent
) -> None:
    if operation.storefront_code != "shopify":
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
    row = db.get(ShopifyFulfillmentSync, operation.id)
    if row and (row.target_status == "completed" or row.target_status == target):
        return
    db.flush()
    snapshot = _snapshot(db, operation, event, target, row.payload_json if row else None)
    if not row:
        row = ShopifyFulfillmentSync(
            order_operation_id=operation.id, event_id=event.id, target_status=target, payload_json=snapshot
        )
        db.add(row)
    else:
        row.event_id, row.target_status = event.id, target
        row.payload_json = snapshot
        row.status, row.attempt_count = "pending", 0
        row.next_attempt_at = datetime.now(UTC)
        row.lease_token = row.lease_expires_at = row.acknowledged_at = (
            row.last_error
        ) = None
    if not snapshot['expected_lines']:
        row.status, row.last_error = 'needs_attention', 'Source line identities are missing or ambiguous. Physical work is saved; review the Shopify order before reflecting it.'
    db.flush()


def _snapshot(db, operation, event, target, previous):
    if previous and previous.get('expected_lines'):
        facts = {k: previous[k] for k in ('expected_total', 'expected_currency', 'expected_lines')}
    else:
        lines = db.scalars(select(OrderOperationLine).where(OrderOperationLine.order_operation_id == operation.id)).all()
        expected = []
        seen = set()
        for line in lines:
            key = str(line.external_line_ref or '').removeprefix('gid://shopify/LineItem/')
            if not key.isascii() or not key.isdecimal() or key in seen or line.quantity_ordered <= 0:
                expected = []
                break
            seen.add(key)
            expected.append({'line_id': key, 'quantity': line.quantity_ordered})
        facts = {'expected_total': str(operation.order_total_amount), 'expected_currency': operation.currency_code,
            'expected_lines': sorted(expected, key=lambda item: item['line_id'])}
    occurred = event.occurred_at
    if occurred.tzinfo is None:
        occurred = occurred.replace(tzinfo=UTC)
    return {**facts, 'event_id': str(event.id), 'target_status': target, 'occurred_at': occurred.isoformat()}


def deliver_pending_milestones(db: Session, *, limit: int = 1) -> int:
    settings = get_settings()
    if not settings.shopify_fulfillment_sync_enabled:
        return 0
    accepted = 0
    for _ in range(limit):
        now = datetime.now(UTC)
        row = db.scalar(
            select(ShopifyFulfillmentSync)
            .where(
                or_(
                    and_(
                        ShopifyFulfillmentSync.status.in_(["pending", "retrying"]),
                        ShopifyFulfillmentSync.next_attempt_at <= now,
                    ),
                    and_(
                        ShopifyFulfillmentSync.status == "sending",
                        ShopifyFulfillmentSync.lease_expires_at <= now,
                    ),
                )
            )
            .order_by(ShopifyFulfillmentSync.next_attempt_at)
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
                "This parcel was returned, cancelled, refunded or closed before Shopify acknowledged it. Review the source status.",
            )
            db.commit()
            continue
        source_ref = derive_ymir_order_source_ref(op)
        source_id = (source_ref or '').removeprefix('shopify_order:')
        if (op.storefront_code != 'shopify' or not (source_ref or '').startswith('shopify_order:')
                or not source_id.isascii() or not source_id.isdecimal()):
            row.status, row.last_error = 'needs_attention', 'The saved Shopify order identity requires review; physical work is saved.'
            db.commit()
            continue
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
        payload = dict(row.payload_json)
        db.commit()
        outcome, error = (
            "retrying",
            "Shopify has not acknowledged this milestone. Physical work is saved; synchronization will retry.",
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
            if response.status_code in {409, 422}:
                outcome, error = (
                    "needs_attention",
                    "Shopify payment, amount or status conflicts with Cart. Review the source before retrying.",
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
            update(ShopifyFulfillmentSync)
            .where(
                ShopifyFulfillmentSync.order_operation_id == oid,
                ShopifyFulfillmentSync.event_id == event_id,
                ShopifyFulfillmentSync.lease_token == token,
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
    row = db.get(ShopifyFulfillmentSync, order_id)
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
        select(ShopifyFulfillmentSync)
        .where(ShopifyFulfillmentSync.order_operation_id == order_id)
        .with_for_update()
    )
    if row is None or row.status not in {"needs_attention", "retrying"}:
        raise HTTPException(409, "There is no failed Shopify milestone to retry")
    row.status, row.next_attempt_at, row.last_error = "pending", datetime.now(UTC), None
    db.commit()
