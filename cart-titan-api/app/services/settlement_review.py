from __future__ import annotations

from typing import Any

import httpx
from fastapi import HTTPException, status

from app.config import get_settings


class SettlementReviewBridgeUnavailable(Exception):
    pass


def list_settlement_batches(
    *,
    provider: str | None,
    status_filter: str | None,
    search: str | None,
    limit: int,
    offset: int,
) -> dict[str, Any]:
    return _ymir_get(
        "/internal/finance/settlements",
        params={
            "provider": provider,
            "status": status_filter,
            "search": search,
            "limit": limit,
            "offset": offset,
        },
    )


def get_settlement_detail(*, provider_code: str, settlement_reference: str) -> dict[str, Any]:
    return _ymir_get(f"/internal/finance/settlements/{provider_code}/{settlement_reference}", params={})


def resolve_settlement_exception(*, exception_id: str, action: str, note: str) -> dict[str, Any]:
    return _ymir_post(
        f"/internal/finance/settlement-exceptions/{exception_id}/resolve",
        payload={"action": action, "note": note},
    )


def post_settlement_to_odoo(*, provider_code: str, settlement_reference: str, closure_note: str | None) -> dict[str, Any]:
    return _ymir_post(
        f"/internal/finance/settlements/{provider_code}/{settlement_reference}/post-to-odoo",
        payload={"closure_note": closure_note},
    )


def _ymir_get(path: str, *, params: dict[str, Any]) -> dict[str, Any]:
    settings = get_settings()
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        raise SettlementReviewBridgeUnavailable("Ymir settlement bridge is not configured.")

    filtered_params = {key: value for key, value in params.items() if value not in (None, "")}
    try:
        response = httpx.get(
            f"{settings.ymir_admin_base_url.rstrip('/')}{path}",
            params=filtered_params,
            headers={"Authorization": f"Bearer {settings.ymir_api_token}"},
            timeout=settings.ymir_request_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        raise SettlementReviewBridgeUnavailable("Ymir settlement bridge is temporarily unavailable.") from exc

    if response.status_code == status.HTTP_404_NOT_FOUND:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="settlement_not_found")
    try:
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise SettlementReviewBridgeUnavailable("Ymir settlement bridge returned an invalid response.") from exc

    if not isinstance(payload, dict):
        raise SettlementReviewBridgeUnavailable("Ymir settlement bridge returned an invalid payload.")
    return payload


def _ymir_post(path: str, *, payload: dict[str, Any]) -> dict[str, Any]:
    settings = get_settings()
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        raise SettlementReviewBridgeUnavailable("Ymir settlement bridge is not configured.")

    try:
        response = httpx.post(
            f"{settings.ymir_admin_base_url.rstrip('/')}{path}",
            json=payload,
            headers={"Authorization": f"Bearer {settings.ymir_api_token}"},
            timeout=settings.ymir_request_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        raise SettlementReviewBridgeUnavailable("Ymir settlement bridge is temporarily unavailable.") from exc

    if response.status_code == status.HTTP_404_NOT_FOUND:
        if "/settlement-exceptions/" in path:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="settlement_exception_not_found")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="settlement_not_found")
    try:
        response.raise_for_status()
        body = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise SettlementReviewBridgeUnavailable("Ymir settlement bridge returned an invalid response.") from exc
    if not isinstance(body, dict):
        raise SettlementReviewBridgeUnavailable("Ymir settlement bridge returned an invalid payload.")
    return body
