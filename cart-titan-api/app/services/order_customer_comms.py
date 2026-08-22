from __future__ import annotations

from datetime import UTC, datetime

import httpx

from app.config import get_settings
from app.models.operations import FulfillmentRoute, OrderOperation, Provider
from app.repositories.operations import OrderOperationContext
from app.schemas.operations import OrderCustomerCommsResponse
from app.services.token_auth import AuthContext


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

    items = payload.get("items") or []
    local_can_retry = can_retry_customer_comms(auth)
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


def send_order_feedback_notification(
    *,
    context: OrderOperationContext,
    route: FulfillmentRoute | None,
    feedback_url: str,
    trigger_event_type: str,
    provider: Provider | None = None,
) -> dict[str, object] | None:
    source_ref = derive_ymir_order_source_ref(context.operation)
    recipient_email = _derive_customer_email(context.operation)
    if source_ref is None or recipient_email is None:
        return None

    settings = get_settings()
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        return None

    payload = {
        "event_type": "order_feedback_requested",
        "source_ref": source_ref,
        "recipient": {
            "email": recipient_email,
            "name": context.operation.customer_name_snapshot,
        },
        "payload": {
            "order": {
                "number": context.operation.external_order_ref,
                "customer_name": context.operation.customer_name_snapshot,
            },
            "feedback": {
                "form_url": feedback_url,
                "trigger_event_type": trigger_event_type,
            },
            "fulfillment": {
                "mode": context.operation.fulfillment_label,
                "option": context.operation.fulfillment_option_label,
                "route_code": context.operation.route_code,
                "route_name": route.name if route is not None else None,
                "provider_name": provider.name if provider is not None else None,
                "delivered_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            },
        },
        "occurrence_key": f"order_feedback_requested:{source_ref}:{trigger_event_type}",
    }

    try:
        response = httpx.post(
            f"{settings.ymir_admin_base_url.rstrip('/')}/internal/notifications/cart-titan/fulfillment",
            json=payload,
            headers={"Authorization": f"Bearer {settings.ymir_api_token}"},
            timeout=settings.ymir_request_timeout_seconds,
        )
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError):
        return None


def _unavailable_response(
    *,
    customer_name: str | None,
    source_ref: str | None = None,
    reason: str,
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
                "latest_status": None,
                "latest_status_label": None,
                "latest_event_type": None,
                "latest_event_label": None,
                "latest_at": None,
                "latest_failure_reason": None,
            },
            "items": [],
        }
    )


def _derive_customer_email(operation: OrderOperation) -> str | None:
    customer_ref = str(operation.customer_ref or "").strip().lower()
    return customer_ref if "@" in customer_ref else None
