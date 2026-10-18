"""Durability and ownership at the Cart -> Ymir acceptance boundary."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import UTC, datetime, timedelta
import os
from threading import Event
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

from app.config import RuntimeSettings
from app.models import Base, FulfillmentRoute, OrderOperation
from app.models.operations import NotificationHandoff
from app.services.notification_handoff import enqueue_notification, deliver_pending_notifications, list_notification_handoffs


@pytest.fixture(params=["sqlite", "postgres"])
def engine(request, tmp_path):
    url = f"sqlite:///{tmp_path / 'handoff.db'}" if request.param == "sqlite" else os.getenv("CT_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("PostgreSQL required in deployment gate")
    base = create_engine(url)
    schema = "handoff_" + uuid4().hex
    if request.param == "postgres":
        with base.begin() as conn:
            conn.execute(text(f"CREATE SCHEMA {schema}"))
        isolated = base.execution_options(schema_translate_map={None: schema})
    else:
        isolated = base
    try:
        Base.metadata.create_all(isolated)
        yield isolated
    finally:
        if request.param == "postgres":
            with base.begin() as conn:
                conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        base.dispose()


@pytest.fixture
def order_id(engine):
    with Session(engine) as db:
        db.add(FulfillmentRoute(route_code="pickup", route_name="Pickup", handover_mode="pickup"))
        db.flush()
        order = OrderOperation(external_order_ref="WOO-HANDOFF", storefront_code="woocommerce", channel_code="ECOM", route_code="pickup", current_status="ready", payment_state="cleared", customer_name_snapshot="Fixture", currency_code="NGN", order_total_amount=1000)
        db.add(order)
        db.commit()
        return order.id


@pytest.fixture
def payload():
    return {"source_ref":"woo_order:WOO-HANDOFF", "event_type":"pickup_ready", "occurrence_key":"pickup_ready:woo_order:WOO-HANDOFF", "recipient":{"email":"fixture@example.invalid"}, "payload":{"original":"snapshot"}}


def seed_intent(engine, order_id, payload):
    with Session(engine) as db:
        enqueue_notification(db, order_id=order_id, payload=payload)
        db.commit()
        return db.scalar(select(NotificationHandoff.id))


def test_order_and_intent_rollback_together_and_committed_intent_survives_new_session(engine, order_id, payload):
    with Session(engine) as db:
        db.get(OrderOperation, order_id).current_status = "in_progress"
        enqueue_notification(db, order_id=order_id, payload=payload)
        db.rollback()
    with Session(engine) as db:
        assert db.get(OrderOperation, order_id).current_status == "ready"
        assert db.scalar(select(func.count()).select_from(NotificationHandoff)) == 0
        db.get(OrderOperation, order_id).current_status = "in_progress"
        enqueue_notification(db, order_id=order_id, payload=payload)
        db.commit()
    with Session(engine) as db:
        assert db.get(OrderOperation, order_id).current_status == "in_progress"
        assert db.scalar(select(NotificationHandoff)).status == "pending"


def test_repeat_action_keeps_first_payload_and_does_not_expose_recipient(engine, order_id, payload):
    seed_intent(engine, order_id, payload)
    changed = deepcopy(payload)
    changed["recipient"]["email"] = " FIXTURE@example.invalid "
    changed["payload"] = {"later":"value"}
    with Session(engine) as db:
        enqueue_notification(db, order_id=order_id, payload=changed)
        db.commit()
        assert db.scalar(select(func.count()).select_from(NotificationHandoff)) == 1
        assert db.scalar(select(NotificationHandoff)).payload == payload
        visible = list_notification_handoffs(db, order_id)
        assert visible[0]["status"] == "pending"
        assert "recipient" not in visible[0] and "payload" not in visible[0]


def test_lost_acceptance_response_retries_identical_payload_after_restart(engine, order_id, payload, monkeypatch):
    row_id = seed_intent(engine, order_id, payload)
    monkeypatch.setattr("app.services.operations.get_settings", lambda: RuntimeSettings(ymir_admin_base_url="https://ymir.invalid", ymir_api_token="test-token"))
    calls = []
    def post(url, *, json, **kwargs):
        calls.append(deepcopy(json))
        if len(calls) == 1:
            raise httpx.ReadTimeout("Acceptance response lost")
        return httpx.Response(200, request=httpx.Request("POST", url), json={"notification_id":"same-identity"})
    monkeypatch.setattr("app.services.operations.httpx.post", post)
    with Session(engine) as db:
        assert deliver_pending_notifications(db) == 0
    with Session(engine) as db:
        row = db.get(NotificationHandoff, row_id)
        assert row.status == "retrying" and row.attempt_count == 1
        assert db.get(OrderOperation, order_id).current_status == "ready"
        assert deliver_pending_notifications(db) == 0  # Backoff prevents a tight retry loop.
        db.get(NotificationHandoff, row_id).next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    with Session(engine) as db:
        assert deliver_pending_notifications(db) == 1
        row = db.get(NotificationHandoff, row_id)
        assert row.status == "accepted" and row.attempt_count == 2 and row.accepted_at
        assert deliver_pending_notifications(db) == 0
    assert calls == [payload, payload]


def test_expired_claim_is_recovered_after_worker_crash(engine, order_id, payload, monkeypatch):
    row_id = seed_intent(engine, order_id, payload)
    def crash(_):
        raise RuntimeError("Worker died after committing its claim")
    monkeypatch.setattr("app.services.operations._post_fulfillment_notification_to_ymir", crash)
    with Session(engine) as db, pytest.raises(RuntimeError):
        deliver_pending_notifications(db)
    with Session(engine) as db:
        row = db.get(NotificationHandoff, row_id)
        assert row.status == "sending" and row.attempt_count == 1
        row.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    monkeypatch.setattr("app.services.operations._post_fulfillment_notification_to_ymir", lambda _: True)
    with Session(engine) as db:
        assert deliver_pending_notifications(db) == 1
        assert db.get(NotificationHandoff, row_id).attempt_count == 2


def test_slow_http_holds_no_database_lock_and_another_worker_does_not_duplicate(engine, order_id, payload, monkeypatch):
    row_id = seed_intent(engine, order_id, payload)
    started, release = Event(), Event()
    calls = []
    def slow_post(body):
        calls.append(body)
        started.set()
        assert release.wait(10)
        return True
    monkeypatch.setattr("app.services.operations._post_fulfillment_notification_to_ymir", slow_post)
    def run():
        with Session(engine) as db:
            return deliver_pending_notifications(db)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(run)
        try:
            assert started.wait(10)
            assert pool.submit(run).result(timeout=5) == 0
            with Session(engine) as db:
                # NOWAIT fails immediately if HTTP still holds either PostgreSQL lock.
                db.scalar(select(NotificationHandoff).where(NotificationHandoff.id == row_id).with_for_update(nowait=True))
                order = db.scalar(select(OrderOperation).where(OrderOperation.id == order_id).with_for_update(nowait=True))
                order.customer_name_snapshot = "Saved while HTTP waits"
                db.commit()
        finally:
            release.set()
        assert first.result(timeout=10) == 1
    assert calls == [payload]


def test_expired_worker_cannot_overwrite_new_owner_acceptance(engine, order_id, payload, monkeypatch):
    row_id = seed_intent(engine, order_id, payload)
    calls = []
    def post(body):
        calls.append(body)
        if len(calls) == 1:
            with Session(engine) as recovery:
                recovery.get(NotificationHandoff, row_id).lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
                recovery.commit()
                assert deliver_pending_notifications(recovery) == 1
            return False  # The stale owner's failure must not erase acceptance.
        return True
    monkeypatch.setattr("app.services.operations._post_fulfillment_notification_to_ymir", post)
    with Session(engine) as db:
        assert deliver_pending_notifications(db) == 0
    with Session(engine) as db:
        row = db.get(NotificationHandoff, row_id)
        assert row.status == "accepted" and row.attempt_count == 2 and row.last_error is None
    assert calls == [payload, payload]


def test_migration_adds_empty_queue_and_repeat_upgrade_preserves_pending_work(engine, order_id, payload):
    import importlib.util
    from pathlib import Path
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    spec = importlib.util.spec_from_file_location("handoff_migration", Path("alembic/versions/20261018_0034_notification_handoff.py"))
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    NotificationHandoff.__table__.drop(engine)
    def upgrade():
        with engine.begin() as conn:
            if engine.dialect.name == "postgresql":
                schema = engine.get_execution_options()["schema_translate_map"][None]
                conn.execute(text(f"SET LOCAL search_path TO {schema}"))
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
    upgrade()
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(NotificationHandoff)) == 0
    row_id = seed_intent(engine, order_id, payload)
    upgrade()
    with Session(engine) as db:
        assert db.get(NotificationHandoff, row_id).payload == payload
        assert db.get(OrderOperation, order_id).current_status == "ready"
