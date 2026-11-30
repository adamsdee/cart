"""Idempotent test fixtures for the isolated Cart sandbox."""
from datetime import datetime
from decimal import Decimal
from sqlalchemy import select
from app.models.operations import FulfillmentRoute, OrderOperation, OrderOperationLine, Provider


def seed_sandbox_fixtures(db, rows):
    routes = [
        ("sandbox_delivery", "Sandbox delivery", "manual", "provider_delivery", "immediate"),
        ("sandbox_lekki_pickup", "Lekki store pickup", "pickup", "store_pickup", "immediate"),
        ("sandbox_surulere_pickup", "Surulere store pickup", "pickup", "store_pickup", "arrival_required"),
        ("sandbox_locker_pickup", "Lekki smart locker", "pickup", "locker_pickup", "deposit_required"),
    ]
    for code, name, handover, method, policy in routes:
        if db.get(FulfillmentRoute, code) is None:
            db.add(FulfillmentRoute(route_code=code, route_name=name, handover_mode=handover, provider_fulfillment_method_code=method, pickup_readiness_policy=policy))
    for code, name in [("sandbox_partner_a", "Test logistics partner A"), ("sandbox_partner_b", "Test logistics partner B")]:
        if db.get(Provider, code) is None:
            db.add(Provider(provider_code=code, provider_name=name, provider_mode="manual_update", approval_status="approved", is_active=True,
                contact_name="Sandbox operator", contact_phone="0000000000", office_address="Sandbox only", service_codes=["standard", "same_day", "extended"],
                coverage_codes=["lagos_island", "lagos_mainland", "interstate"], fulfillment_method_codes=["provider_delivery"],
                integration_enabled=False, supports_api=False, requires_manual_update=True))
    db.flush()
    added = 0
    for row in rows:
        ref = row["external_order_ref"]
        if db.scalar(select(OrderOperation.id).where(OrderOperation.storefront_code == "sandbox_import", OrderOperation.external_order_ref == ref)):
            continue
        route = row.get("route_code", "sandbox_delivery")
        pickup_label = {"sandbox_lekki_pickup": "Lekki store", "sandbox_surulere_pickup": "Surulere store", "sandbox_locker_pickup": "Lekki smart locker"}.get(route)
        order = OrderOperation(external_order_ref=ref, storefront_code="sandbox_import", channel_code="ECOM", route_code=route,
            service_level_code="pickup" if pickup_label else "standard", pickup_location_code=route if pickup_label else None, pickup_location_label=pickup_label,
            delivery_address_line_1=None if pickup_label else "Test delivery address", current_status="needs_printing", payment_state=row["payment_state"],
            is_actionable=row["payment_state"] == "cleared", customer_name_snapshot=row["customer_name_snapshot"], currency_code=row["currency_code"],
            order_total_amount=Decimal(str(row["order_total_amount"])), checkout_delivery_charge_amount=Decimal(str(row["checkout_delivery_charge_amount"])),
            placed_at=datetime.fromisoformat(row["placed_at"]) if row["placed_at"] else None, active_attempt_key=f"sandbox_import:{ref}:1")
        db.add(order)
        db.flush()
        for n, item in enumerate(row["items"], 1):
            db.add(OrderOperationLine(order_operation_id=order.id, external_line_ref=f"item-{n}", sku=item["sku"], product_name_snapshot=item["product_name_snapshot"],
                quantity_ordered=item["quantity_ordered"], unit_price_amount=Decimal(str(item["unit_price_amount"])), line_total_amount=Decimal(str(item["line_total_amount"]))))
        added += 1
    db.flush()
    return added
