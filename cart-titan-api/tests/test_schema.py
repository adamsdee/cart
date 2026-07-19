from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import build_engine, build_session_factory
from app.models import (
    Base,
    FulfillmentRoute,
    OrderOperation,
    PaymentTransactionSnapshot,
    PrintBatch,
    PrintBatchItem,
    Provider,
    ProviderContractDocument,
    ProviderAssignment,
    ResolutionCase,
)


def _build_session() -> Session:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    return session_factory()


def test_order_operation_active_attempt_key_is_unique_when_present() -> None:
    with _build_session() as session:
        session.add(
            FulfillmentRoute(
                route_code="standard_delivery",
                route_name="Standard Delivery",
                handover_mode="provider_dispatch",
            )
        )
        session.add_all(
            [
                OrderOperation(
                    external_order_ref="ORD-001",
                    storefront_code="woo",
                    channel_code="ECOM",
                    route_code="standard_delivery",
                    current_status="needs_printing",
                    payment_state="cleared",
                    is_actionable=True,
                    customer_name_snapshot="Jane Doe",
                    currency_code="NGN",
                    order_total_amount=Decimal("5000.00"),
                    active_attempt_key="woo:ORD-001:standard_delivery",
                ),
                OrderOperation(
                    external_order_ref="ORD-001",
                    storefront_code="woo",
                    channel_code="ECOM",
                    route_code="standard_delivery",
                    current_status="needs_resolution",
                    payment_state="failed",
                    is_actionable=False,
                    customer_name_snapshot="Jane Doe",
                    currency_code="NGN",
                    order_total_amount=Decimal("5000.00"),
                    active_attempt_key="woo:ORD-001:standard_delivery",
                ),
            ]
        )

        with pytest.raises(IntegrityError):
            session.commit()


def test_provider_assignment_history_and_resolution_tables_support_multiple_records() -> None:
    with _build_session() as session:
        session.add(
            FulfillmentRoute(
                route_code="pickup_lekki",
                route_name="Pickup Lekki",
                handover_mode="pickup",
            )
        )
        session.add(
            Provider(
                provider_code="fez",
                provider_name="Fez",
                provider_mode="sheet_update",
                requires_manual_update=True,
            )
        )
        operation = OrderOperation(
            external_order_ref="ORD-200",
            storefront_code="woo",
            channel_code="ECOM",
            route_code="pickup_lekki",
            current_status="ready",
            payment_state="cleared",
            is_actionable=True,
            customer_name_snapshot="John Doe",
            currency_code="NGN",
            order_total_amount=Decimal("148477.78"),
            checkout_delivery_charge_amount=Decimal("2500.00"),
            payment_cleared_at=datetime.now(UTC),
        )
        session.add(operation)
        session.flush()

        session.add_all(
            [
                ProviderAssignment(
                    order_operation_id=operation.id,
                    provider_code="fez",
                    provider_mode="sheet_update",
                    assignment_status="assigned",
                    assigned_by="ops-1",
                    estimated_delivery_cost_amount=Decimal("2200.00"),
                ),
                ProviderAssignment(
                    order_operation_id=operation.id,
                    provider_code="fez",
                    provider_mode="sheet_update",
                    assignment_status="reassigned",
                    assigned_by="ops-2",
                    estimated_delivery_cost_amount=Decimal("2300.00"),
                    provider_reference="FEZ-7781",
                ),
            ]
        )
        session.add(
            ResolutionCase(
                order_operation_id=operation.id,
                resolution_type="cancellation",
                resolution_stage="pre_handover",
                current_status="requested",
                request_source="customer_contact",
                request_channel="whatsapp",
                requires_approval=True,
            )
        )
        session.add(
            PaymentTransactionSnapshot(
                order_operation_id=operation.id,
                payment_provider_code="paystack",
                payment_method_code="card",
                provider_transaction_ref="433736_1783894752",
                currency_code="NGN",
                amount_captured=Decimal("148477.78"),
                payment_status="captured",
                verification_status="verified",
            )
        )
        session.commit()

        assert session.query(ProviderAssignment).count() == 2
        assert session.query(ResolutionCase).count() == 1
        assert session.query(PaymentTransactionSnapshot).count() == 1


def test_print_batch_items_link_real_order_operations() -> None:
    with _build_session() as session:
        session.add(
            FulfillmentRoute(
                route_code="standard_delivery",
                route_name="Standard Delivery",
                handover_mode="provider_dispatch",
            )
        )
        operation = OrderOperation(
            external_order_ref="ORD-PRINT-1",
            storefront_code="shopify",
            channel_code="WHOLESALE",
            route_code="standard_delivery",
            current_status="needs_printing",
            payment_state="cleared",
            is_actionable=True,
            customer_name_snapshot="Print Test",
            currency_code="NGN",
            order_total_amount=Decimal("12000.00"),
            latest_operational_event_at=datetime.now(UTC),
        )
        batch = PrintBatch(
            batch_type="daily_slip_run",
            printed_by="processor-1",
            document_count=1,
        )
        session.add_all([operation, batch])
        session.flush()
        session.add(PrintBatchItem(print_batch_id=batch.id, order_operation_id=operation.id))
        session.commit()

        row = session.query(PrintBatchItem).one()
        assert row.print_batch_id == batch.id
        assert row.order_operation_id == operation.id


def test_provider_supports_capabilities_approval_and_contract_metadata() -> None:
    with _build_session() as session:
        provider = Provider(
            provider_code="fez",
            provider_name="Fez Logistics",
            provider_mode="sheet_update",
            service_codes=["lagos_standard"],
            coverage_codes=["lagos_mainland"],
            fulfillment_method_codes=["provider_delivery", "provider_pickup"],
            approval_status="draft",
            approval_required=True,
            pickup_integration_mode="api",
            delivery_integration_mode="sheet_update",
            pickup_integration_configured=True,
            delivery_integration_configured=True,
            integration_enabled=True,
            contact_name="Ops Team",
            office_address="Festac, Lagos",
        )
        session.add(provider)
        session.flush()

        session.add(
            ProviderContractDocument(
                provider_code="fez",
                document_type="signed_contract",
                file_name="fez-agreement.pdf",
                storage_key="contracts/fez-agreement.pdf",
                storage_url="https://files.example/fez-agreement.pdf",
                document_status="uploaded",
                uploaded_by="ops@buybetter.ng",
            )
        )
        session.commit()

        row = session.query(Provider).filter(Provider.provider_code == "fez").one()
        document = session.query(ProviderContractDocument).filter(ProviderContractDocument.provider_code == "fez").one()

        assert row.fulfillment_method_codes == ["provider_delivery", "provider_pickup"]
        assert row.approval_status == "draft"
        assert row.pickup_integration_mode == "api"
        assert row.delivery_integration_configured is True
        assert document.document_type == "signed_contract"
