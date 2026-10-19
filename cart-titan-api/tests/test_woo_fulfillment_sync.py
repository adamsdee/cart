from datetime import UTC, datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4
import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.config import RuntimeSettings
from app.models import FulfillmentEvent, OrderOperation
from app.models.operations import WooFulfillmentSync
from app.services.woo_fulfillment_sync import (
    enqueue_milestone,
    deliver_pending_milestones,
    retry_sync,
)
from test_notification_handoff import engine, order_id


def milestone(db, oid, event_type="handover_recorded", target="in_progress"):
    op = db.get(OrderOperation, oid)
    op.current_status = target
    event = FulfillmentEvent(
        order_operation_id=oid,
        event_type=event_type,
        from_status="ready",
        to_status=target,
        actor_type="user",
        actor_ref="fixture",
    )
    db.add(event)
    db.flush()
    enqueue_milestone(db, op, event)
    return event


@pytest.fixture(autouse=True)
def enabled(monkeypatch):
    monkeypatch.setattr(
        "app.services.woo_fulfillment_sync.get_settings",
        lambda: RuntimeSettings(
            woo_fulfillment_sync_enabled=True,
            ymir_admin_base_url="https://ymir.invalid",
            ymir_api_token="fixture",
        ),
    )


def test_only_physical_milestones_enqueue_and_rollback_with_the_action(
    engine, order_id
):
    with Session(engine) as db:
        for event, target in [
            ("order_picked", "picked"),
            ("qc_passed", "ready"),
            ("status_overridden", "in_progress"),
        ]:
            milestone(db, order_id, event, target)
        assert db.get(WooFulfillmentSync, order_id) is None
        milestone(db, order_id)
        db.rollback()
        assert db.get(WooFulfillmentSync, order_id) is None
        milestone(db, order_id)
        db.commit()
    with Session(engine) as db:
        assert db.get(WooFulfillmentSync, order_id).target_status == "shipped"
        milestone(db, order_id, "provider_status_updated", "delivered")
        db.commit()
        row = db.get(WooFulfillmentSync, order_id)
        assert row.target_status == "completed" and row.status == "pending"
        milestone(db, order_id)
        db.commit()
        assert row.target_status == "completed"


def test_lost_response_retries_same_event_after_backoff_and_keeps_physical_work(
    engine, order_id, monkeypatch
):
    calls = []

    def post(url, **kwargs):
        calls.append(kwargs["json"])
        if len(calls) == 1:
            raise httpx.ReadTimeout("lost response")
        return httpx.Response(200, json={"status": "updated"})

    monkeypatch.setattr("app.services.woo_fulfillment_sync.httpx.post", post)
    with Session(engine) as db:
        milestone(db, order_id)
        db.commit()
        assert deliver_pending_milestones(db) == 0
        assert db.get(OrderOperation, order_id).current_status == "in_progress"
        row = db.get(WooFulfillmentSync, order_id)
        assert row.status == "retrying"
        assert deliver_pending_milestones(db) == 0
        row.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    with Session(engine) as db:
        assert deliver_pending_milestones(db) == 1
        assert db.get(WooFulfillmentSync, order_id).status == "updated"
        assert deliver_pending_milestones(db) == 0
    assert calls[0] == calls[1]


def test_source_conflict_is_visible_and_retry_does_not_repeat_dispatch(
    engine, order_id, monkeypatch
):
    monkeypatch.setattr(
        "app.services.woo_fulfillment_sync.httpx.post",
        lambda *a, **k: httpx.Response(409),
    )
    with Session(engine) as db:
        milestone(db, order_id)
        db.commit()
        deliver_pending_milestones(db)
        assert db.get(WooFulfillmentSync, order_id).status == "needs_attention"
        retry_sync(db, order_id)
        assert db.get(WooFulfillmentSync, order_id).status == "pending"
        assert db.scalar(select(func.count()).select_from(FulfillmentEvent)) == 1
        db.get(OrderOperation, order_id).current_status = "returned_complete"
        db.commit()
        monkeypatch.setattr(
            "app.services.woo_fulfillment_sync.httpx.post",
            lambda *a, **k: pytest.fail("No stale dispatch after physical return"),
        )
        deliver_pending_milestones(db)
        assert db.get(WooFulfillmentSync, order_id).status == "needs_attention"


def test_disabled_staging_worker_keeps_intents_without_contacting_woo(
    engine, order_id, monkeypatch
):
    monkeypatch.setattr(
        "app.services.woo_fulfillment_sync.get_settings", lambda: RuntimeSettings()
    )
    monkeypatch.setattr(
        "httpx.post", lambda *a, **k: pytest.fail("Staging must not contact Woo")
    )
    with Session(engine) as db:
        milestone(db, order_id)
        db.commit()
        assert deliver_pending_milestones(db) == 0
        assert db.get(WooFulfillmentSync, order_id).status == "pending"


def test_worker_lease_releases_locks_and_stale_dispatch_ack_cannot_overwrite_completion(
    engine, order_id, monkeypatch
):
    started, release = Event(), Event()

    def slow(*a, **k):
        started.set()
        assert release.wait(10)
        return httpx.Response(200, json={"status": "updated"})

    monkeypatch.setattr("app.services.woo_fulfillment_sync.httpx.post", slow)
    with Session(engine) as db:
        milestone(db, order_id)
        db.commit()

    def run():
        with Session(engine) as db:
            return deliver_pending_milestones(db)

    with ThreadPoolExecutor(max_workers=2) as pool:
        future = pool.submit(run)
        try:
            assert started.wait(10)
            with Session(engine) as db:
                milestone(db, order_id, "provider_status_updated", "delivered")
                db.commit()
        finally:
            release.set()
        assert future.result(timeout=10) == 0
    with Session(engine) as db:
        row = db.get(WooFulfillmentSync, order_id)
        assert row.target_status == "completed" and row.status == "pending"


def test_verified_fez_collection_queues_one_feedback_and_one_completion_without_http(
    engine, order_id, monkeypatch
):
    from app.services.fez_locker import _advance_from_fez_status
    from app.models.operations import NotificationHandoff

    monkeypatch.setattr(
        "app.services.order_customer_comms.get_settings",
        lambda: RuntimeSettings(
            ymir_admin_base_url="https://ymir.invalid", ymir_api_token="fixture"
        ),
    )
    monkeypatch.setattr(
        "httpx.post", lambda *a, **k: pytest.fail("No HTTP during verified collection")
    )
    with Session(engine) as db:
        operation = db.get(OrderOperation, order_id)
        operation.customer_email = operation.customer_ref = "fixture@example.invalid"
        _advance_from_fez_status(
            db,
            operation=operation,
            normalized_status="picked_up",
            actor_ref="fez_webhook",
        )
        _advance_from_fez_status(
            db,
            operation=operation,
            normalized_status="picked_up",
            actor_ref="fez_webhook",
        )
        db.commit()
        assert operation.current_status == "pickup_completed"
        assert db.get(WooFulfillmentSync, order_id).target_status == "completed"
        handoffs = list(db.scalars(select(NotificationHandoff)))
        assert len(handoffs) == 1
        assert handoffs[0].payload["event_type"] == "order_feedback_requested"
        assert handoffs[0].payload["payload"]["feedback"]["form_url"]
