"""Needs Resolution prioritises queue entry, rather than purchase or note time."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.main import app
from app.models import FulfillmentEvent, OrderOperation, ResolutionCase
from test_api_workflow import _build_session, _seed_foundation, _client_with_seed, _login


BASE = datetime(2026, 10, 25, 10, 0, tzinfo=UTC)


@pytest.fixture
def queue():
    with _build_session() as db:
        first = _seed_foundation(db)
        first.external_order_ref = "OLDER-PURCHASE"
        first.current_status = "needs_resolution"
        first.placed_at = BASE - timedelta(days=10)
        first.created_at = BASE - timedelta(days=10)
        first.latest_operational_event_at = BASE
        second = OrderOperation(external_order_ref="NEWER-PURCHASE", storefront_code=first.storefront_code,
            channel_code=first.channel_code, route_code=first.route_code, current_status="needs_resolution",
            payment_state="cleared", is_actionable=True, customer_name_snapshot="Second customer",
            currency_code="NGN", order_total_amount=Decimal("10000"),
            placed_at=BASE - timedelta(days=1), created_at=BASE - timedelta(days=1),
            latest_operational_event_at=BASE)
        db.add(second); db.commit()
        client = _client_with_seed(db); _login(client, "processor@buybetter.ng")
        yield db, first, second, client
    app.dependency_overrides.clear()


def event(db, order, when, before="ready_to_pack"):
    db.add(FulfillmentEvent(order_operation_id=order.id, event_type="test_resolution_entry",
        from_status=before, to_status="needs_resolution", actor_type="user", occurred_at=when))
    db.commit()


def refs(client, **params):
    response = client.get("/orders", params={"bucket": "needs_resolution", **params})
    assert response.status_code == 200, response.text
    return [row["external_order_ref"] for row in response.json()["items"]]


def test_recent_queue_entry_is_first_even_for_an_old_purchase_and_paginates(queue):
    db, older, newer, client = queue
    event(db, older, BASE)
    event(db, newer, BASE - timedelta(hours=2))
    # A newer note/event on the earlier entrant must not promote it.
    newer.latest_operational_event_at = BASE + timedelta(hours=1); db.commit()
    event(db, newer, BASE + timedelta(hours=1), before="needs_resolution")
    assert refs(client) == [older.external_order_ref, newer.external_order_ref]
    assert refs(client, limit=1) == [older.external_order_ref]
    assert refs(client, limit=1, offset=1) == [newer.external_order_ref]


def test_an_order_reentering_the_queue_moves_to_the_top(queue):
    db, older, newer, client = queue
    event(db, older, BASE)
    event(db, newer, BASE - timedelta(hours=2))
    event(db, newer, BASE + timedelta(hours=1))
    assert refs(client) == [newer.external_order_ref, older.external_order_ref]


def test_new_open_case_is_used_even_when_physical_status_does_not_change(queue):
    db, older, newer, client = queue
    event(db, older, BASE)
    # This order previously had a resolved issue; its new post-delivery case is newer.
    event(db, newer, BASE - timedelta(days=1))
    newer.current_status = "delivered"
    case = ResolutionCase(order_operation_id=newer.id, resolution_type="refund_review",
        resolution_stage="post_handover", current_status="requested", request_source="customer_service",
        request_channel="phone", created_at=BASE + timedelta(hours=1))
    db.add(case); db.commit()
    assert refs(client) == [newer.external_order_ref, older.external_order_ref]
    # The ordinary completed queue still includes its real physical outcome.
    completed = client.get("/orders?bucket=completed")
    assert completed.status_code == 200
    assert completed.json()["items"][0]["id"] == str(newer.id)


def test_missing_entry_history_has_a_stable_creation_time_fallback(queue):
    _, older, newer, client = queue
    assert refs(client) == [newer.external_order_ref, older.external_order_ref]
