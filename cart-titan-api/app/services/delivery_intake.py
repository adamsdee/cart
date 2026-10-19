"""Create fulfillment work from a verified existing POS sale."""

from decimal import Decimal
from uuid import UUID

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import DeliveryArea, FulfillmentEvent, OrderOperation
from app.services.operations import _infer_coverage_code_from_area
from app.services.token_auth import AuthContext
from app.services.ymir_ingest import ingest_ymir_normalized_order


def fetch_sale(reference: str) -> dict:
    settings = get_settings()
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        raise HTTPException(503, "Source-sale lookup is not configured")
    try:
        response = httpx.get(
            f"{settings.ymir_admin_base_url.rstrip('/')}/internal/delivery-sales",
            params={"reference": reference},
            headers={"Authorization": f"Bearer {settings.ymir_api_token}"},
            timeout=settings.ymir_request_timeout_seconds,
        )
        if response.status_code in {404, 409, 422}:
            raise HTTPException(
                response.status_code,
                response.json().get("detail", "Review the source receipt"),
            )
        response.raise_for_status()
        body = response.json()
        if (
            not isinstance(body, dict)
            or not str(body.get("source_ref", "")).startswith("pos_order:")
            or body.get("payment_state") != "cleared"
        ):
            raise ValueError("Invalid sale snapshot")
        return body
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            503,
            "Odoo sale lookup is unavailable. Retry without creating a second sale.",
        ) from exc


def existing_delivery(db: Session, source_ref: str):
    return db.scalar(
        select(OrderOperation).where(
            OrderOperation.storefront_code == "odoo_pos",
            OrderOperation.external_order_ref == source_ref,
        )
    )


def intake_areas(db: Session) -> list[dict]:
    areas = db.scalars(
        select(DeliveryArea)
        .where(
            DeliveryArea.store_code == "woocommerce", DeliveryArea.is_active.is_(True)
        )
        .order_by(DeliveryArea.state_code, DeliveryArea.city_label)
    )
    return [
        {
            "code": area.delivery_area_code,
            "label": area.city_label,
            "state_code": area.state_code,
            "coverage_code": _infer_coverage_code_from_area(area),
        }
        for area in areas
        if area.zone_group_code != "international"
        and _infer_coverage_code_from_area(area)
    ]


def create_delivery(db: Session, *, auth: AuthContext, payload) -> UUID:
    existing = existing_delivery(db, payload.source_ref)
    if existing:
        return existing.id
    sale = fetch_sale(payload.source_ref)
    if sale["source_ref"] != payload.source_ref or sale["revision"] != payload.revision:
        raise HTTPException(
            409,
            "The source sale changed. Look up the receipt again and review it before creating delivery work.",
        )
    area = db.scalar(
        select(DeliveryArea).where(
            DeliveryArea.store_code == "woocommerce",
            DeliveryArea.delivery_area_code == payload.area_code,
            DeliveryArea.is_active.is_(True),
        )
    )
    coverage = _infer_coverage_code_from_area(area) if area else None
    if not area or area.zone_group_code == "international" or not coverage:
        raise HTTPException(422, "Select an active supported delivery area")
    customer = sale["customer"]
    name = customer.get("name") or payload.recipient_name
    phone = customer.get("phone") or payload.recipient_phone
    if not name or not name.strip() or not phone or not phone.strip():
        raise HTTPException(
            422, "A recipient name and phone number are required for delivery"
        )
    body = {
        "external_order_id": sale["source_ref"],
        "placed_at": sale["placed_at"],
        "occurred_at": sale["placed_at"],
        "store_code": "woocommerce",
        "route_code": "standard_delivery",
        "route_name": "Standard Delivery",
        "fulfillment_mode": "delivery",
        "fulfillment_method_code": "provider_delivery",
        "service_level_code": "standard",
        "coverage_code": coverage,
        "state_code": area.state_code,
        "delivery_area_code": area.delivery_area_code,
        "total": sale["total"],
        "currency_code": sale["currency"],
        "checkout_delivery_charge_amount": "0",
        "payment_state": "cleared",
        "is_actionable": True,
        "odoo_sale_order_ref": sale["source_ref"],
        "customer": {
            "name": name.strip(),
            "phone": phone.strip(),
            "email": customer.get("email"),
        },
        "shipping_address": {
            "address_1": payload.address_1.strip(),
            "address_2": (payload.address_2 or "").strip(),
            "city": area.city_label,
            "state": area.state_code,
            "country": "NG",
        },
        "line_items": [
            {
                "id": line["source_line_id"],
                "sku": line["sku"],
                "name": line["name"],
                "quantity": line["quantity"],
                "unit_price": str(
                    Decimal(line["line_total"]) / Decimal(line["quantity"])
                ),
            }
            for line in sale["lines"]
        ],
    }
    try:
        oid, created = ingest_ymir_normalized_order(
            db,
            {
                "source_system": "odoo_pos",
                "channel_code": "POS",
                "external_id": sale["source_ref"],
                "payload": body,
            },
            commit=False,
            update_existing=False,
        )
        if not created:
            db.commit()
            return oid
        db.add(
            FulfillmentEvent(
                order_operation_id=oid,
                event_type="existing_sale_delivery_created",
                actor_type="user",
                actor_ref=auth.email,
                note=f"{payload.origin.title()} delivery from paid receipt {sale['receipt_number']} ({sale['branch']}). Goods confirmed still at BuyBetter; source sale, payment and stock unchanged.",
            )
        )
        db.commit()
        return oid
    except IntegrityError:
        db.rollback()
        existing = existing_delivery(db, payload.source_ref)
        if existing:
            return existing.id
        raise
