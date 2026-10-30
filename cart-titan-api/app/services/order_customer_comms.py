from __future__ import annotations

import logging
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.operations import FulfillmentRoute, HandoverRecord, OrderOperation, Provider
from app.repositories.operations import OrderOperationContext
from app.schemas.operations import CustomerCommRetryResponse, OrderCustomerCommsResponse
from app.services.token_auth import AuthContext

logger = logging.getLogger(__name__)


def fetch_order_customer_comms(*, operation: OrderOperation, auth: AuthContext) -> OrderCustomerCommsResponse:
    source_ref = derive_ymir_order_source_ref(operation)
    if source_ref is None:
        return _unavailable_response(
            customer_name=operation.customer_name_snapshot,
            reason="Customer comms are not linked for this order record yet.",
        )

    settings = get_settings()
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        return _unavailable_response(
            customer_name=operation.customer_name_snapshot,
            source_ref=source_ref,
            reason="Ymir customer comms bridge is not configured.",
        )

    try:
        response = httpx.get(
            f"{settings.ymir_admin_base_url.rstrip('/')}/internal/orders/{source_ref}/customer-comms",
            headers={"Authorization": f"Bearer {settings.ymir_api_token}"},
            timeout=settings.ymir_request_timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        return _unavailable_response(
            customer_name=operation.customer_name_snapshot,
            source_ref=source_ref,
            reason="Customer comms are temporarily unavailable from Ymir.",
        )

    local_can_retry = can_retry_customer_comms(auth)
    items = payload.get("items") or []
    for item in items:
        item["can_retry"] = bool(item.get("can_retry")) and local_can_retry

    summary = dict(payload.get("summary") or {})
    summary["retryable"] = sum(1 for item in items if item.get("can_retry"))

    return OrderCustomerCommsResponse.model_validate(
        {
            "status": "available",
            "source_ref": payload.get("source_ref") or source_ref,
            "customer_name": payload.get("customer_name") or operation.customer_name_snapshot,
            "customer_email": payload.get("customer_email"),
            "unavailable_reason": None,
            "summary": summary,
            "items": items,
        }
    )


def retry_order_customer_comm_notification(notification_id: UUID) -> CustomerCommRetryResponse:
    settings = get_settings()
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="ymir_customer_comms_bridge_unconfigured")

    url = f"{settings.ymir_admin_base_url.rstrip('/')}/internal/notifications/{notification_id}/retry"
    headers = {"Authorization": f"Bearer {settings.ymir_api_token}"}
    try:
        response = httpx.post(url, headers=headers, timeout=settings.ymir_request_timeout_seconds)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="ymir_customer_comms_unavailable") from exc

    if response.status_code >= 400:
        detail = None
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = None
        raise HTTPException(status_code=response.status_code, detail=detail or "ymir_customer_comms_retry_failed")

    try:
        payload = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="ymir_customer_comms_retry_invalid_response") from exc

    return CustomerCommRetryResponse.model_validate(
        {
            "status": payload.get("status") or "queued",
            "notification_id": payload.get("notification", {}).get("notification_id") or notification_id,
            "queued_at": payload.get("queued_at"),
        }
    )


def replay_order_customer_comms(*, operation: OrderOperation, auth: AuthContext) -> dict[str, object]:
    if not can_retry_customer_comms(auth):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")

    source_ref = derive_ymir_order_source_ref(operation)
    if source_ref is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="ymir_source_ref_unavailable")

    settings = get_settings()
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="ymir_customer_comms_bridge_unconfigured")

    url = f"{settings.ymir_admin_base_url.rstrip('/')}/internal/orders/{source_ref}/customer-comms/replay"
    headers = {"Authorization": f"Bearer {settings.ymir_api_token}"}
    try:
        response = httpx.post(url, headers=headers, timeout=settings.ymir_request_timeout_seconds)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="ymir_customer_comms_unavailable") from exc

    if response.status_code >= 400:
        detail = None
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = None
        raise HTTPException(status_code=response.status_code, detail=detail or "ymir_customer_comms_replay_failed")

    try:
        payload = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="ymir_customer_comms_replay_invalid_response") from exc
    return payload


def derive_ymir_order_source_ref(operation: OrderOperation) -> str | None:
    external_ref = str(operation.external_order_ref or "").strip()
    if not external_ref:
        return None
    if external_ref.startswith(("woo_order:", "shopify_order:")):
        return external_ref

    storefront_code = str(operation.storefront_code or "").strip().lower()
    if storefront_code in {"woocommerce", "woo", "woo_ecom"}:
        return f"woo_order:{external_ref}"
    if storefront_code in {"shopify", "shopify_wholesale"}:
        return f"shopify_order:{external_ref}"
    return None


def can_retry_customer_comms(auth: AuthContext) -> bool:
    return any(
        permission in auth.permissions
        for permission in {
            "exception.manage",
            "order.status.override",
            "pickup.notification.send",
            "handover.record",
            "provider_status.update",
            "payment_verification.review",
        }
    )


def send_fulfillment_notification(
    *,
    context: OrderOperationContext,
    route: FulfillmentRoute | None,
    event_type: str,
    handover: HandoverRecord | None = None,
    provider: Provider | None = None,
) -> bool:
    return (
        _send_cart_titan_notification(
            context=context,
            route=route,
            event_type=event_type,
            handover=handover,
            provider=provider,
        )
        is not None
    )


def send_order_feedback_notification(
    *,
    context: OrderOperationContext,
    route: FulfillmentRoute | None,
    feedback_url: str,
    trigger_event_type: str,
    provider: Provider | None = None,
    handoff_db: Session | None = None,
) -> dict[str, object] | None:
    return _send_cart_titan_notification(
        context=context,
        route=route,
        event_type="order_feedback_requested",
        provider=provider,
        payload_overrides={
            "feedback": {
                "form_url": feedback_url,
                "trigger_event_type": trigger_event_type,
            },
            "fulfillment": {
                "delivered_at": _format_datetime(datetime.now(UTC)),
            },
        },
        occurrence_key_suffix=trigger_event_type,
        handoff_db=handoff_db,
    )


def _send_cart_titan_notification(
    *,
    context: OrderOperationContext,
    route: FulfillmentRoute | None,
    event_type: str,
    handover: HandoverRecord | None = None,
    provider: Provider | None = None,
    handoff_db: Session | None = None,
    payload_overrides: dict[str, object] | None = None,
    occurrence_key_suffix: str | None = None,
) -> dict[str, object] | None:
    source_ref = derive_ymir_order_source_ref(context.operation)
    recipient_email = _derive_customer_email(context.operation)
    if source_ref is None or recipient_email is None:
        return None

    settings = get_settings()
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        return None

    payload = _build_fulfillment_payload(
        context=context,
        route=route,
        event_type=event_type,
        handover=handover,
        provider=provider,
    )
    if payload_overrides:
        payload = _merge_payload(payload, payload_overrides)
    occurrence_key = f"{event_type}:{source_ref}"
    if occurrence_key_suffix:
        occurrence_key = f"{occurrence_key}:{occurrence_key_suffix}"
    request_payload = {
        "event_type": event_type,
        "source_ref": source_ref,
        "recipient": {
            "email": recipient_email,
            "name": context.operation.customer_name_snapshot,
        },
        "payload": payload,
        "occurrence_key": occurrence_key,
    }
    if handoff_db is not None:
        from app.services.notification_handoff import enqueue_notification
        enqueue_notification(handoff_db, order_id=context.operation.id, payload=request_payload)
        return {"status": "requested"}
    try:
        response = httpx.post(
            f"{settings.ymir_admin_base_url.rstrip('/')}/internal/notifications/cart-titan/fulfillment",
            json=request_payload,
            headers={"Authorization": f"Bearer {settings.ymir_api_token}"},
            timeout=settings.ymir_request_timeout_seconds,
        )
        response.raise_for_status()
        try:
            return response.json()
        except (AttributeError, ValueError):
            return {"status": "requested"}
    except httpx.HTTPError:
        logger.exception("Failed to send %s fulfillment notification for %s", event_type, source_ref)
        return None


def _merge_payload(payload: dict[str, object], overrides: dict[str, object]) -> dict[str, object]:
    merged = dict(payload)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = {**merged[key], **value}  # type: ignore[operator]
        else:
            merged[key] = value
    return merged


def _unavailable_response(
    *,
    customer_name: str | None,
    reason: str,
    source_ref: str | None = None,
) -> OrderCustomerCommsResponse:
    return OrderCustomerCommsResponse.model_validate(
        {
            "status": "unavailable",
            "source_ref": source_ref,
            "customer_name": customer_name,
            "customer_email": None,
            "unavailable_reason": reason,
            "summary": {
                "total_notifications": 0,
                "sent": 0,
                "pending": 0,
                "processing": 0,
                "failed": 0,
                "suppressed": 0,
                "retryable": 0,
            },
            "items": [],
        }
    )


def _build_fulfillment_payload(
    *,
    context: OrderOperationContext,
    route: FulfillmentRoute | None,
    event_type: str,
    handover: HandoverRecord | None,
    provider: Provider | None,
) -> dict[str, object]:
    operation = context.operation
    route_label = route.route_name if route is not None else "BuyBetter Fulfillment"
    provider_name = provider.provider_name if provider is not None else _fallback_provider_name(context)
    support_phone = (provider.contact_phone if provider is not None else None) or "+234 800 BUYBETTER"
    provider_address = provider.office_address if provider is not None else None
    store = {
        "name": route_label,
        "short_name": route_label,
        "address_line_1": "12 Admiralty Way",
        "address_line_2": "Lekki Phase 1, Lagos",
        "hours": "Please contact support for opening hours.",
        "support_phone": support_phone,
        "support_phone_e164": support_phone,
    }
    item_rows = [
        {
            "name": _line_display_name(line.product_name_snapshot, line.variant_name_snapshot),
            "quantity": line.quantity_ordered,
            "price": _format_money(operation.currency_code, line.unit_price_amount),
            "total": _format_money(operation.currency_code, line.line_total_amount),
            "unit_price": _format_money(operation.currency_code, line.unit_price_amount),
            "size": None,
        }
        for line in context.lines
    ]
    payload: dict[str, object] = {
        "brand": {
            "company_name": "BuyBetter",
            "ops_label": "Operations",
            "primary_color": "#0f766e",
            "text_color": "#111827",
        },
        "order": {
            "number": operation.external_order_ref,
            "placed_at": _format_datetime(operation.placed_at),
            "purchased_at": _format_datetime(operation.placed_at),
            "subtotal_amount": _format_money(operation.currency_code, operation.order_total_amount),
            "tax_amount": _format_money(operation.currency_code, Decimal("0")),
            "tax_rate": None,
            "total_amount": _format_money(operation.currency_code, operation.order_total_amount),
            "payment_method": None,
            "receipt_url": None,
        },
        "store": store,
        "booking_url": "https://consult.buybetter.ng/",
        "returns_window_days": 30,
        "reply_to_is_monitored": False,
        "items": item_rows,
    }

    if event_type == "pickup_ready":
        payload["order"] = {
            **payload["order"],
            "pickup_code": operation.external_order_ref,
            "pickup_window": "Please collect during the confirmed pickup window.",
            "ready_at": _format_datetime(datetime.now(UTC)),
        }
        payload["store"] = {
            **store,
            "name": "Lekki Store" if route_label == "BuyBetter Fulfillment" else route_label,
            "short_name": "Lekki Store" if route_label == "BuyBetter Fulfillment" else route_label,
            "address_line_1": provider_address or route_label,
            "hours": "Please contact support for pickup hours.",
        }
        payload["fulfillment"] = {
            "pickup_store": route_label,
            "hours": "Please contact support for pickup hours.",
            "hold_until": None,
            "pickup_code": operation.external_order_ref,
            "map_url": None,
        }
        return payload

    payload["order"] = {
        **payload["order"],
        "route_type": route_label,
        "delivery_window": "Your delivery is now in progress.",
    }
    payload["delivery"] = {
        "provider_name": provider_name,
        "destination_label": "your saved delivery address",
        "support_phone": support_phone,
        "issue_note": "We will keep you updated if anything changes.",
    }
    payload["fulfillment"] = {
        "carrier": provider_name,
        "service": "standard",
        "destination": "your saved delivery address",
        "eta": "Your delivery is now in progress.",
        "dispatched_at": _format_datetime(handover.handed_over_at if handover is not None else None),
        "tracking_url": None,
    }
    return payload


def _derive_customer_email(operation: OrderOperation) -> str | None:
    candidate = str(operation.customer_ref or "").strip()
    if "@" not in candidate:
        return None
    return candidate


def _fallback_provider_name(context: OrderOperationContext) -> str:
    latest_assignment = context.assignments[0] if context.assignments else None
    if latest_assignment is not None and latest_assignment.provider_code:
        return latest_assignment.provider_code.upper()
    return "BuyBetter Logistics"


def _line_display_name(product_name: str, variant_name: str | None) -> str:
    if variant_name:
        return f"{product_name} - {variant_name}"
    return product_name


def _format_datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    normalized = value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
    return normalized.strftime("%Y-%m-%d %I:%M %p UTC")


def _format_money(currency_code: str, amount: Decimal | None) -> str | None:
    if amount is None:
        return None
    normalized = amount.quantize(Decimal("0.01"))
    prefix = "₦" if currency_code.upper() == "NGN" else f"{currency_code.upper()} "
    return f"{prefix}{normalized:,.2f}"
