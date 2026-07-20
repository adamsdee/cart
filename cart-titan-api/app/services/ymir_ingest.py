from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.operations import FulfillmentRoute, OrderOperation, OrderOperationLine
from app.repositories.operations import get_order_operation_by_source
from app.services.service_levels import canonical_service_level_code


def ingest_ymir_normalized_order(db: Session, envelope: dict) -> tuple[UUID, bool]:
    payload = envelope.get("payload") or {}
    external_order_id = str(payload.get("external_order_id") or envelope["external_id"])
    storefront_code = str(envelope.get("source_system") or "ymir")
    existing = get_order_operation_by_source(db, storefront_code=storefront_code, external_order_ref=external_order_id)
    if existing is not None:
        return existing.id, False

    _ensure_standard_route(db)
    customer = payload.get("customer") or {}
    line_items = payload.get("line_items") or []
    checkout_delivery_charge = _decimal_or_none(payload.get("checkout_delivery_charge_amount"))
    service_level_code = canonical_service_level_code(payload.get("service_level_code"))
    line_total = sum((_decimal_or_zero(row.get("unit_price")) * _decimal_or_zero(row.get("quantity"))) for row in line_items)
    order_total = line_total + (checkout_delivery_charge or Decimal("0"))
    occurred_at = _parse_datetime(payload.get("occurred_at") or envelope.get("occurred_at"))

    operation = OrderOperation(
        external_order_ref=external_order_id,
        storefront_code=storefront_code,
        channel_code=str(envelope["channel_code"]),
        route_code="standard_delivery",
        service_level_code=service_level_code,
        current_status="needs_printing",
        payment_state=str(payload.get("payment_state") or "cleared"),
        is_actionable=payload.get("is_actionable", True),
        customer_ref=customer.get("email") or customer.get("phone"),
        customer_name_snapshot=customer.get("name") or "Customer",
        currency_code=str(payload.get("currency_code") or "NGN"),
        order_total_amount=order_total,
        checkout_delivery_charge_amount=checkout_delivery_charge,
        placed_at=occurred_at,
        payment_cleared_at=occurred_at,
        active_attempt_key=f"{storefront_code}:{external_order_id}:1",
    )
    db.add(operation)
    db.flush()
    for index, row in enumerate(line_items, start=1):
        quantity = int(_decimal_or_zero(row.get("quantity")))
        unit_price = _decimal_or_zero(row.get("unit_price"))
        sku = str(row.get("sku") or f"unknown-{index}")
        db.add(
            OrderOperationLine(
                order_operation_id=operation.id,
                external_line_ref=str(row.get("id") or index),
                product_ref=row.get("product_ref") or f"sku:{sku}",
                sku=sku,
                product_name_snapshot=row.get("name") or sku,
                variant_name_snapshot=row.get("variant_name"),
                quantity_ordered=quantity,
                unit_price_amount=unit_price,
                line_total_amount=unit_price * Decimal(quantity),
            )
        )
    db.commit()
    return operation.id, True


def _ensure_standard_route(db: Session) -> None:
    if db.get(FulfillmentRoute, "standard_delivery") is None:
        db.add(
            FulfillmentRoute(
                route_code="standard_delivery",
                route_name="Standard delivery",
                handover_mode="provider_dispatch",
                requires_provider_assignment=True,
            )
        )
        db.flush()


def _decimal_or_none(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(str(value))


def _decimal_or_zero(value: object) -> Decimal:
    return _decimal_or_none(value) or Decimal("0")


def _parse_datetime(value: object) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
