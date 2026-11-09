from __future__ import annotations

from decimal import Decimal

from app.db.session import build_engine, build_session_factory
from app.models import Base, DeliveryArea, FulfillmentRoute, OrderOperation
from app.services.order_mapping_backfill import backfill_order_delivery_mappings


def test_backfill_order_delivery_mappings_repairs_printing_blocker_from_delivery_area() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()
    session.add(
        FulfillmentRoute(
            route_code="standard_delivery",
            route_name="Standard delivery",
            handover_mode="provider_dispatch",
            provider_fulfillment_method_code="provider_delivery",
        )
    )
    session.add(
        DeliveryArea(
            store_code="uby",
            delivery_area_code="agungi",
            state_code="LA",
            city_label="Agungi",
            zone_group_code="dual_option",
        )
    )
    session.add(
        OrderOperation(
            external_order_ref="433742",
            storefront_code="woocommerce",
            channel_code="ECOM",
            route_code="standard_delivery",
            service_level_code="standard",
            coverage_code=None,
            delivery_area_code="agungi",
            state_code=None,
            current_status="needs_printing",
            payment_state="cleared",
            is_actionable=True,
            customer_name_snapshot="Jane Doe",
            currency_code="NGN",
            order_total_amount=Decimal("10000.00"),
            active_attempt_key="woocommerce:433742:1",
        )
    )
    session.commit()

    dry_run = backfill_order_delivery_mappings(session)
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "433742").one()
    assert dry_run.updated == 1
    assert dry_run.dry_run is True
    assert operation.state_code is None
    assert operation.coverage_code is None

    applied = backfill_order_delivery_mappings(session, apply=True)
    session.refresh(operation)
    assert applied.updated == 1
    assert applied.dry_run is False
    assert operation.state_code == "LA"
    assert operation.coverage_code == "lagos_island"

    second = backfill_order_delivery_mappings(session, apply=True)
    assert second.updated == 0
