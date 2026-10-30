"""No duplicate parcels across transactions, concurrency and uncertain responses."""
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import OrderOperation, OrderOperationLine, ProviderOrderSubmission, Provider, FulfillmentRoute, FulfillmentLogicRule
from app.services.fez_locker import auto_submit_fez_locker_order, deliver_pending_fez_bookings, submit_fez_locker_order
from test_fez_locker_submission import _settings
from test_notification_handoff import engine  # Existing isolated SQLite/PostgreSQL fixture.


@pytest.fixture
def seeded(engine, monkeypatch):
    monkeypatch.setattr("app.services.fez_locker.get_settings", lambda: _settings(auto_submit=True))
    with Session(engine) as db:
        db.add(Provider(provider_code="fez", provider_name="Fez", provider_mode="api", approval_status="approved", integration_enabled=True))
        db.add(FulfillmentRoute(route_code="abuja_fez_locker_pickup", route_name="Abuja FEZ", handover_mode="pickup", provider_fulfillment_method_code="locker_pickup"))
        db.flush()
        db.add(FulfillmentLogicRule(rule_name="Apo", area_label="Apo", store_code="uby", scope_type="pickup_point", pickup_location_code="abuja_apo_ap_locker", provider_code="fez", fulfillment_method_code="locker_pickup", provider_location_id="2100016566", provider_location_address="Fixture locker", approval_status="approved", is_active=True))
        order = OrderOperation(external_order_ref="519999", storefront_code="woocommerce", channel_code="ECOM", route_code="abuja_fez_locker_pickup", pickup_location_code="abuja_apo_ap_locker", current_status="needs_printing", payment_state="cleared", is_actionable=True, customer_name_snapshot="Fixture", customer_phone="08000000000", currency_code="NGN", order_total_amount=15500)
        db.add(order)
        db.flush()
        db.add(OrderOperationLine(order_operation_id=order.id, external_line_ref="1", product_ref="fixture", sku="FIXTURE", product_name_snapshot="Fixture", quantity_ordered=1, unit_price_amount=15500, line_total_amount=15500))
        db.commit()
        return order.id


def enqueue(engine, order_id):
    with Session(engine) as db:
        auto_submit_fez_locker_order(db, operation=db.get(OrderOperation, order_id), actor_ref="fixture")
        db.commit()
        return db.scalar(select(ProviderOrderSubmission.id))


def auth_response():
    return httpx.Response(200, json={"status": "Success", "authDetails": {"authToken": "fixture"}})


def test_rollback_discards_booking_and_committed_work_survives_new_session(engine, seeded):
    with Session(engine) as db:
        operation = db.get(OrderOperation, seeded)
        operation.current_status = "ready"
        auto_submit_fez_locker_order(db, operation=operation, actor_ref="fixture")
        db.rollback()
    with Session(engine) as db:
        assert db.get(OrderOperation, seeded).current_status == "needs_printing"
        assert db.scalar(select(ProviderOrderSubmission)) is None
    row_id = enqueue(engine, seeded)
    with Session(engine) as db:
        assert db.get(ProviderOrderSubmission, row_id).submission_status == "pending"


@pytest.mark.parametrize("failure", ["timeout", "non_json", "no_reference", "server_error"])
def test_uncertain_create_is_never_retried_by_worker_manual_or_replayed_completion(engine, seeded, monkeypatch, failure):
    row_id = enqueue(engine, seeded)
    creates = []
    def post(url, **kwargs):
        if url.endswith("/user/authenticate"):
            return auth_response()
        creates.append(kwargs["json"])
        if failure == "timeout":
            raise httpx.ReadTimeout("Response lost after acceptance")
        if failure == "non_json":
            return httpx.Response(502, text="upstream")
        return httpx.Response(500 if failure == "server_error" else 200, json={"status": "Success"})
    monkeypatch.setattr("app.services.fez_locker.httpx.post", post)
    with Session(engine) as db:
        assert deliver_pending_fez_bookings(db) == 1
        assert deliver_pending_fez_bookings(db) == 0
        result = submit_fez_locker_order(db, order_operation_id=seeded, actor_ref="fixture")
        assert result.status == "unknown"
        auto_submit_fez_locker_order(db, operation=db.get(OrderOperation, seeded), actor_ref="woocommerce_order_completed")
        db.commit()
        assert deliver_pending_fez_bookings(db) == 0
        row = db.get(ProviderOrderSubmission, row_id)
        assert row.submission_status == "unknown" and row.attempt_count == 1
        assert row.provider_reference is None
    assert len(creates) == 1


def test_current_payment_hold_stops_already_queued_work(engine, seeded, monkeypatch):
    row_id = enqueue(engine, seeded)
    with Session(engine) as db:
        db.get(OrderOperation, seeded).payment_state = "pending"
        db.commit()
    monkeypatch.setattr("app.services.fez_locker.httpx.post", lambda *a, **kw: pytest.fail("Held order must not call FEZ"))
    with Session(engine) as db:
        deliver_pending_fez_bookings(db)
        row = db.get(ProviderOrderSubmission, row_id)
        assert row.submission_status == "blocked" and row.attempt_count == 0


def test_crash_after_claim_expires_to_unknown_not_a_new_request(engine, seeded, monkeypatch):
    row_id = enqueue(engine, seeded)
    def crash(*a, **kw):
        raise SystemExit("worker stopped")
    monkeypatch.setattr("app.services.fez_locker.httpx.post", crash)
    with Session(engine) as db, pytest.raises(SystemExit):
        deliver_pending_fez_bookings(db)
    with Session(engine) as db:
        row = db.get(ProviderOrderSubmission, row_id)
        assert row.submission_status == "submitting"
        row.execution_deadline = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    monkeypatch.setattr("app.services.fez_locker.httpx.post", lambda *a, **kw: pytest.fail("Do not retry expired claim"))
    with Session(engine) as db:
        deliver_pending_fez_bookings(db)
        assert db.get(ProviderOrderSubmission, row_id).submission_status == "unknown"


def test_sender_does_not_hold_order_lock_and_competing_executor_cannot_duplicate(engine, seeded, monkeypatch):
    if engine.dialect.name != "postgresql":
        return  # SQLite does not implement row-level locks; PostgreSQL runs this assertion.
    row_id = enqueue(engine, seeded)
    sending, release = Event(), Event()
    creates = []
    def post(url, **kwargs):
        if url.endswith("/user/authenticate"):
            return auth_response()
        creates.append(kwargs["json"])
        sending.set()
        assert release.wait(10)
        return httpx.Response(200, json={"status": "Success", "orderNos": {"519999": "FEZ-FIXTURE"}, "delivery_OTP": "private"})
    monkeypatch.setattr("app.services.fez_locker.httpx.post", post)
    def send():
        with Session(engine) as db:
            return deliver_pending_fez_bookings(db)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(send)
        try:
            assert sending.wait(10)
            with Session(engine) as db:
                # NOWAIT would fail if the sender held the business lock during HTTP.
                order = db.scalar(select(OrderOperation).where(OrderOperation.id == seeded).with_for_update(nowait=True))
                assert order is not None
                db.rollback()
            assert pool.submit(send).result(timeout=5) == 0
        finally:
            release.set()
        assert first.result(timeout=5) == 1
    with Session(engine) as db:
        row = db.get(ProviderOrderSubmission, row_id)
        assert row.provider_reference == "FEZ-FIXTURE"
        assert row.response_payload_json == {"status": "Success", "orderNo": "FEZ-FIXTURE"}
    assert len(creates) == 1


def test_stale_sender_cannot_overwrite_expired_claim(engine, seeded, monkeypatch):
    row_id = enqueue(engine, seeded)
    def post(url, **kwargs):
        if url.endswith("/user/authenticate"):
            return auth_response()
        with Session(engine) as other:
            other.execute(update(ProviderOrderSubmission).where(ProviderOrderSubmission.id == row_id).values(
                submission_status="unknown", execution_token=None, execution_deadline=None))
            other.commit()
        return httpx.Response(200, json={"status": "Success", "orderNos": {"519999": "LATE-REFERENCE"}})
    monkeypatch.setattr("app.services.fez_locker.httpx.post", post)
    with Session(engine) as db:
        deliver_pending_fez_bookings(db)
        row = db.get(ProviderOrderSubmission, row_id)
        assert row.submission_status == "unknown" and row.provider_reference is None


def test_payment_revoked_during_authentication_prevents_create(engine, seeded, monkeypatch):
    row_id = enqueue(engine, seeded)
    def post(url, **kwargs):
        assert url.endswith("/user/authenticate"), "Revoked payment must not reach create"
        with Session(engine) as other:
            other.get(OrderOperation, seeded).payment_state = "pending"
            other.commit()
        return auth_response()
    monkeypatch.setattr("app.services.fez_locker.httpx.post", post)
    with Session(engine) as db:
        deliver_pending_fez_bookings(db)
        assert db.get(ProviderOrderSubmission, row_id).submission_status == "blocked"
