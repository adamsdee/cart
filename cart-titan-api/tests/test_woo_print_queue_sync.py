from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from app.db.session import build_engine, build_session_factory
from app.models import Base
from app.models.operations import FulfillmentEvent, OrderOperation
from app.services.source_reconciliation import SourceReconciliationResult
from app.services.woo_print_queue_sync import sync_woo_needs_printing_statuses


def _session():
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return build_session_factory(engine)()


def _operation(external_order_ref: str) -> OrderOperation:
    return OrderOperation(
        external_order_ref=external_order_ref,
        storefront_code="woocommerce",
        channel_code="ECOM",
        route_code="standard_delivery",
        current_status="needs_printing",
        payment_state="cleared",
        is_actionable=True,
        customer_name_snapshot="Customer",
        currency_code="NGN",
        order_total_amount=Decimal("1000.00"),
        active_attempt_key=f"woocommerce:{external_order_ref}:1",
    )


def test_sync_keeps_processing_orders_in_needs_printing() -> None:
    with _session() as session:
        operation = _operation("526001")
        session.add(operation)
        session.commit()

        result = sync_woo_needs_printing_statuses(
            session,
            source_fetcher=lambda _: SourceReconciliationResult(
                status="available",
                source_ref="woo_order:526001",
                source_status="processing",
                envelope={"payload": {"external_order_id": "526001", "source_order_status": "processing"}},
            ),
        )

        assert result.changed == 0
        assert result.action_counts == {"keep_processing_needs_printing": 1}
        assert operation.current_status == "needs_printing"
        assert operation.is_actionable is True


def test_sync_applies_safe_terminal_source_status_through_ingest() -> None:
    with _session() as session:
        operation = _operation("526002")
        session.add(operation)
        session.commit()

        def fake_ingest(db, envelope):
            operation.current_status = "cancelled_complete"
            operation.is_actionable = False
            return operation.id, False

        result = sync_woo_needs_printing_statuses(
            session,
            apply=True,
            source_fetcher=lambda _: SourceReconciliationResult(
                status="available",
                source_ref="woo_order:526002",
                source_status="cancelled",
                envelope={"payload": {"external_order_id": "526002", "source_order_status": "cancelled"}},
            ),
            ingest_order=fake_ingest,
        )

        assert result.changed == 1
        assert result.action_counts == {"apply_source_ingest": 1}
        assert operation.current_status == "cancelled_complete"
        assert operation.is_actionable is False


def test_sync_mirrors_on_hold_to_ready_to_pack() -> None:
    with _session() as session:
        operation = _operation("526003")
        session.add(operation)
        session.commit()

        result = sync_woo_needs_printing_statuses(
            session,
            apply=True,
            source_fetcher=lambda _: SourceReconciliationResult(
                status="available",
                source_ref="woo_order:526003",
                source_status="on-hold",
                envelope={"payload": {"external_order_id": "526003", "source_order_status": "on-hold"}},
            ),
        )

        assert result.changed == 1
        assert result.action_counts == {"mirror_source_status": 1}
        assert result.rows[0].target_status == "ready_to_pack"
        assert operation.current_status == "ready_to_pack"
        assert operation.is_actionable is True


def test_sync_mirrors_pickup_ready_statuses_to_ready() -> None:
    with _session() as session:
        operation = _operation("526004")
        session.add(operation)
        session.commit()

        result = sync_woo_needs_printing_statuses(
            session,
            apply=True,
            source_fetcher=lambda _: SourceReconciliationResult(
                status="available",
                source_ref="woo_order:526004",
                source_status="lrfp",
                envelope={"payload": {"external_order_id": "526004", "source_order_status": "lrfp"}},
            ),
        )

        assert result.changed == 1
        assert result.action_counts == {"mirror_source_status": 1}
        assert result.rows[0].target_status == "ready"
        assert operation.current_status == "ready"
        assert operation.is_actionable is True


def test_sync_mirrors_completed_delivery_to_delivered() -> None:
    with _session() as session:
        operation = _operation("526005")
        session.add(operation)
        session.commit()

        result = sync_woo_needs_printing_statuses(
            session,
            apply=True,
            source_fetcher=lambda _: SourceReconciliationResult(
                status="available",
                source_ref="woo_order:526005",
                source_status="completed",
                envelope={"payload": {"external_order_id": "526005", "source_order_status": "completed"}},
            ),
        )

        assert result.changed == 1
        assert result.action_counts == {"mirror_source_status": 1}
        assert result.rows[0].target_status == "delivered"
        assert operation.current_status == "delivered"
        assert operation.is_actionable is False


def test_sync_mirrors_completed_pickup_to_pickup_completed() -> None:
    with _session() as session:
        operation = _operation("526006")
        operation.route_code = "lekki_pickup"
        operation.pickup_location_code = "lekki"
        session.add(operation)
        session.commit()

        result = sync_woo_needs_printing_statuses(
            session,
            apply=True,
            source_fetcher=lambda _: SourceReconciliationResult(
                status="available",
                source_ref="woo_order:526006",
                source_status="completed",
                envelope={"payload": {"external_order_id": "526006", "source_order_status": "completed"}},
            ),
        )

        event = session.query(FulfillmentEvent).filter_by(order_operation_id=operation.id).one()

        assert result.changed == 1
        assert result.action_counts == {"mirror_source_status": 1}
        assert result.rows[0].target_status == "pickup_completed"
        assert operation.current_status == "pickup_completed"
        assert operation.is_actionable is False
        assert event.event_type == "woo_print_queue_status_mirrored"


def test_sync_respects_placed_at_window() -> None:
    with _session() as session:
        before_window = _operation("526007")
        before_window.placed_at = datetime(2026, 9, 13, 23, 59, tzinfo=UTC)
        in_window = _operation("526008")
        in_window.placed_at = datetime(2026, 9, 14, 12, 0, tzinfo=UTC)
        after_window = _operation("526009")
        after_window.placed_at = datetime(2026, 9, 15, 0, 0, tzinfo=UTC)
        session.add_all([before_window, in_window, after_window])
        session.commit()

        result = sync_woo_needs_printing_statuses(
            session,
            apply=True,
            placed_from=datetime(2026, 9, 14, 0, 0, tzinfo=UTC),
            placed_to=datetime(2026, 9, 15, 0, 0, tzinfo=UTC),
            source_fetcher=lambda _: SourceReconciliationResult(
                status="available",
                source_ref="woo_order:526008",
                source_status="completed",
                envelope={"payload": {"external_order_id": "526008", "source_order_status": "completed"}},
            ),
        )

        assert result.scanned == 1
        assert result.changed == 1
        assert result.rows[0].external_order_ref == "526008"
        assert before_window.current_status == "needs_printing"
        assert in_window.current_status == "delivered"
        assert after_window.current_status == "needs_printing"


def test_sync_respects_offset() -> None:
    with _session() as session:
        newest = _operation("526011")
        newest.placed_at = datetime(2026, 9, 14, 12, 0, tzinfo=UTC)
        older = _operation("526012")
        older.placed_at = datetime(2026, 9, 14, 11, 0, tzinfo=UTC)
        session.add_all([newest, older])
        session.commit()

        result = sync_woo_needs_printing_statuses(
            session,
            apply=True,
            limit=1,
            offset=1,
            source_fetcher=lambda _: SourceReconciliationResult(
                status="available",
                source_ref="woo_order:526012",
                source_status="completed",
                envelope={"payload": {"external_order_id": "526012", "source_order_status": "completed"}},
            ),
        )

        assert result.scanned == 1
        assert result.changed == 1
        assert result.rows[0].external_order_ref == "526012"
        assert newest.current_status == "needs_printing"
        assert older.current_status == "delivered"


def test_sync_reports_unsupported_non_processing_status_without_mutation() -> None:
    with _session() as session:
        operation = _operation("526010")
        session.add(operation)
        session.commit()

        result = sync_woo_needs_printing_statuses(
            session,
            apply=True,
            source_fetcher=lambda _: SourceReconciliationResult(
                status="available",
                source_ref="woo_order:526010",
                source_status="unknown-custom-state",
                envelope={"payload": {"external_order_id": "526010", "source_order_status": "unknown-custom-state"}},
            ),
        )

        assert result.changed == 0
        assert result.action_counts == {"manual_review_required": 1}
        assert operation.current_status == "needs_printing"
        assert operation.is_actionable is True
