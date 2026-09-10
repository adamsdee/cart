from __future__ import annotations

from dataclasses import dataclass

import httpx

from app.config import get_settings
from app.models.operations import OrderOperation
from app.services.order_customer_comms import derive_ymir_order_source_ref


@dataclass(frozen=True)
class SourceReconciliationResult:
    status: str
    source_ref: str | None = None
    envelope: dict | None = None
    source_status: str | None = None
    source_notes: list[dict] | None = None
    reason: str | None = None

    @property
    def available(self) -> bool:
        return self.status == "available" and isinstance(self.envelope, dict)


def fetch_source_reconciliation_envelope(operation: OrderOperation) -> SourceReconciliationResult:
    source_ref = derive_ymir_order_source_ref(operation)
    if source_ref is None:
        return SourceReconciliationResult(status="unavailable", reason="Order has no supported source reference.")
    if not source_ref.startswith("woo_order:"):
        return SourceReconciliationResult(
            status="unsupported",
            source_ref=source_ref,
            reason="Only WooCommerce order source reconciliation is currently supported.",
        )

    settings = get_settings()
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        return SourceReconciliationResult(
            status="unavailable",
            source_ref=source_ref,
            reason="Ymir source reconciliation bridge is not configured.",
        )

    try:
        response = httpx.post(
            f"{settings.ymir_admin_base_url.rstrip('/')}/internal/orders/{source_ref}/source-reconciliation",
            headers={"Authorization": f"Bearer {settings.ymir_api_token}"},
            timeout=settings.ymir_request_timeout_seconds,
        )
        if response.status_code == 404:
            return SourceReconciliationResult(
                status="not_found",
                source_ref=source_ref,
                reason="Source Woo order was not found in Ymir.",
            )
        if response.status_code == 400:
            return SourceReconciliationResult(
                status="unsupported",
                source_ref=source_ref,
                reason="Ymir does not support reconciliation for this source order.",
            )
        if response.status_code == 409:
            return SourceReconciliationResult(
                status="invalid_source",
                source_ref=source_ref,
                reason="Ymir returned an invalid commercial source snapshot.",
            )
        response.raise_for_status()
        payload = response.json()
    except httpx.HTTPStatusError as exc:
        return SourceReconciliationResult(
            status="unavailable",
            source_ref=source_ref,
            reason=f"Ymir source reconciliation returned HTTP {exc.response.status_code}.",
        )
    except httpx.RequestError as exc:
        return SourceReconciliationResult(
            status="unavailable",
            source_ref=source_ref,
            reason=f"Ymir source reconciliation request failed: {exc.__class__.__name__}.",
        )
    except ValueError:
        return SourceReconciliationResult(
            status="unavailable",
            source_ref=source_ref,
            reason="Ymir source reconciliation returned invalid JSON.",
        )

    envelope = payload.get("envelope") if isinstance(payload, dict) else None
    if not isinstance(envelope, dict):
        return SourceReconciliationResult(
            status="invalid_source",
            source_ref=source_ref,
            reason="Ymir source reconciliation response did not include an order envelope.",
        )
    return SourceReconciliationResult(
        status="available",
        source_ref=str(payload.get("source_ref") or source_ref),
        envelope=envelope,
        source_status=str(payload.get("woo_status") or "").strip().lower() or None,
        source_notes=payload.get("woo_notes") if isinstance(payload.get("woo_notes"), list) else [],
    )
