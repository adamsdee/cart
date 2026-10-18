"""Hand committed notification intents to Ymir; Ymir owns customer delivery."""
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from uuid import UUID, uuid4

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from app.models.operations import NotificationHandoff


def enqueue_notification(db: Session, *, order_id: UUID, payload: dict) -> None:
    # Same identity as the Ymir request across lost responses and process restarts.
    identity = [payload["source_ref"], payload["event_type"], payload["recipient"]["email"].strip().lower(), payload["occurrence_key"]]
    key = sha256(json.dumps(identity, separators=(",", ":")).encode()).hexdigest()
    if db.scalar(select(NotificationHandoff.id).where(NotificationHandoff.idempotency_key == key)):
        return
    db.add(NotificationHandoff(order_operation_id=order_id, idempotency_key=key, payload=payload))
    db.flush()  # The caller's order transaction commits or rolls back this intent.


def deliver_pending_notifications(db: Session, *, limit: int = 20) -> int:
    from app.services.operations import _post_fulfillment_notification_to_ymir, get_settings

    accepted = 0
    for _ in range(limit):
        now = datetime.now(UTC)
        row = db.scalar(select(NotificationHandoff).where(or_(
            and_(NotificationHandoff.status.in_(["pending", "retrying"]), NotificationHandoff.next_attempt_at <= now),
            and_(NotificationHandoff.status == "sending", NotificationHandoff.lease_expires_at <= now),
        )).order_by(NotificationHandoff.next_attempt_at, NotificationHandoff.id).with_for_update(skip_locked=True).limit(1))
        if row is None:
            db.rollback()
            break
        token = uuid4().hex
        row.status = "sending"
        row.lease_token = token
        row.lease_expires_at = now + timedelta(seconds=max(60, 4 * get_settings().ymir_request_timeout_seconds + 30))
        row.attempt_count += 1
        row_id, payload, attempts = row.id, row.payload, row.attempt_count
        db.commit()  # No order or handoff lock is held during HTTP.
        success = _post_fulfillment_notification_to_ymir(payload)
        completed_at = datetime.now(UTC)
        result = db.execute(update(NotificationHandoff).where(
            NotificationHandoff.id == row_id, NotificationHandoff.lease_token == token,
        ).values(
            status="accepted" if success else "retrying",
            accepted_at=completed_at if success else None,
            next_attempt_at=completed_at + timedelta(seconds=min(300, 5 * 2 ** min(attempts, 6))),
            lease_token=None, lease_expires_at=None,
            last_error=None if success else "Ymir has not acknowledged this handoff; it will be retried with the same identity.",
        ))
        db.commit()
        if success and result.rowcount:
            accepted += 1
    return accepted


def list_notification_handoffs(db: Session, order_id: UUID) -> list[dict]:
    return [{"id":str(row.id), "event_type":row.payload["event_type"], "status":row.status,
             "attempt_count":row.attempt_count, "created_at":row.created_at,
             "accepted_at":row.accepted_at, "last_error":row.last_error}
            for row in db.scalars(select(NotificationHandoff).where(NotificationHandoff.order_operation_id == order_id).order_by(NotificationHandoff.created_at.desc()))]
