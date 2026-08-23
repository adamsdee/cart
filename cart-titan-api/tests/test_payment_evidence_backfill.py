from __future__ import annotations

from decimal import Decimal

from app.db.session import build_engine, build_session_factory
from app.models import Base, FulfillmentRoute, OrderOperation, PaymentTransactionSnapshot
from app.services.payment_evidence_backfill import backfill_payment_evidence_from_ymir
from app.services.source_reconciliation import SourceReconciliationResult


def test_backfill_payment_evidence_from_ymir_supports_dry_run_and_apply(monkeypatch) -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()
    _seed_paid_order_missing_payment_snapshot(session, external_order_ref="505228")

    def fake_source_reconciliation(operation):
        assert operation.external_order_ref == "505228"
        return SourceReconciliationResult(
            status="available",
            source_ref="woo_order:505228",
            envelope={
                "channel_code": "WOO_ECOM",
                "external_id": "505228",
                "canonical_ref": "woo_order:505228",
                "occurred_at": "2026-08-09T13:42:00",
                "source_system": "woocommerce",
                "payload": {
                    "external_order_id": "505228",
                    "occurred_at": "2026-08-09T13:42:00",
                    "payment_state": "captured",
                    "payment_gateway_code": "paystack",
                    "payment_reference": "paystack_ref_505228",
                    "currency_code": "NGN",
                    "amount_verified": 4500,
                },
            },
        )

    monkeypatch.setattr("app.services.payment_evidence_backfill.fetch_source_reconciliation_envelope", fake_source_reconciliation)

    dry_run = backfill_payment_evidence_from_ymir(session)
    assert dry_run.scanned == 1
    assert dry_run.repaired == 1
    assert dry_run.dry_run is True
    assert session.query(PaymentTransactionSnapshot).count() == 0

    applied = backfill_payment_evidence_from_ymir(session, apply=True)
    assert applied.scanned == 1
    assert applied.repaired == 1
    assert applied.dry_run is False
    snapshot = session.query(PaymentTransactionSnapshot).one()
    assert snapshot.payment_provider_code == "paystack"
    assert snapshot.provider_transaction_ref == "paystack_ref_505228"
    assert snapshot.amount_captured == Decimal("4500.00")
    assert snapshot.verification_status == "verified"

    second = backfill_payment_evidence_from_ymir(session, apply=True)
    assert second.scanned == 0
    assert second.repaired == 0


def test_backfill_payment_evidence_counts_source_envelopes_without_payment_data(monkeypatch) -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()
    _seed_paid_order_missing_payment_snapshot(session, external_order_ref="505229")

    def fake_source_reconciliation(operation):
        return SourceReconciliationResult(
            status="available",
            source_ref=f"woo_order:{operation.external_order_ref}",
            envelope={
                "channel_code": "WOO_ECOM",
                "external_id": operation.external_order_ref,
                "source_system": "woocommerce",
                "payload": {
                    "external_order_id": operation.external_order_ref,
                    "payment_state": "captured",
                },
            },
        )

    monkeypatch.setattr("app.services.payment_evidence_backfill.fetch_source_reconciliation_envelope", fake_source_reconciliation)

    result = backfill_payment_evidence_from_ymir(session, apply=True)

    assert result.scanned == 1
    assert result.repaired == 0
    assert result.no_payment_evidence == 1
    assert session.query(PaymentTransactionSnapshot).count() == 0


def test_backfill_payment_evidence_reports_unavailable_reasons(monkeypatch) -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()
    _seed_paid_order_missing_payment_snapshot(session, external_order_ref="505230")

    def fake_source_reconciliation(operation):
        return SourceReconciliationResult(
            status="unavailable",
            source_ref=f"woo_order:{operation.external_order_ref}",
            reason="Ymir source reconciliation bridge is not configured.",
        )

    monkeypatch.setattr("app.services.payment_evidence_backfill.fetch_source_reconciliation_envelope", fake_source_reconciliation)

    result = backfill_payment_evidence_from_ymir(session)

    assert result.scanned == 1
    assert result.unavailable == 1
    assert result.unavailable_reasons == {"Ymir source reconciliation bridge is not configured.": 1}
    assert session.query(PaymentTransactionSnapshot).count() == 0


def _seed_paid_order_missing_payment_snapshot(session, *, external_order_ref: str) -> None:
    session.add(
        FulfillmentRoute(
            route_code="standard_delivery",
            route_name="Standard delivery",
            handover_mode="provider_dispatch",
            provider_fulfillment_method_code="provider_delivery",
        )
    )
    session.add(
        OrderOperation(
            external_order_ref=external_order_ref,
            storefront_code="woocommerce",
            channel_code="WOO_ECOM",
            route_code="standard_delivery",
            service_level_code="standard",
            current_status="needs_printing",
            payment_state="cleared",
            is_actionable=True,
            customer_name_snapshot="Jane Doe",
            currency_code="NGN",
            order_total_amount=Decimal("4500.00"),
            active_attempt_key=f"woocommerce:{external_order_ref}:1",
        )
    )
    session.commit()
