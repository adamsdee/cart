from __future__ import annotations

from typing import Any

import httpx
from fastapi import HTTPException, status

from app.config import RuntimeSettings, get_settings


def list_settlements(*, limit: int, offset: int, status_filter: str | None = None) -> dict[str, Any]:
    params: dict[str, Any] = {"limit": limit, "offset": offset}
    if status_filter:
        params["status"] = status_filter
    return _request_ymir("GET", "/internal/finance/settlements", params=params)


def get_settlement(provider_code: str, settlement_reference: str) -> dict[str, Any]:
    return _request_ymir("GET", f"/internal/finance/settlements/{provider_code}/{settlement_reference}")


def resolve_settlement_exception(exception_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    return _request_ymir("POST", f"/internal/finance/settlement-exceptions/{exception_id}/resolve", json=payload)


def post_settlement_to_odoo(provider_code: str, settlement_reference: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return _request_ymir(
        "POST",
        f"/internal/finance/settlements/{provider_code}/{settlement_reference}/post-to-odoo",
        json=payload or {},
    )


def _request_ymir(method: str, path: str, *, params: dict[str, Any] | None = None, json: dict[str, Any] | None = None) -> dict[str, Any]:
    settings = get_settings()
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="ymir_finance_bridge_unconfigured")

    response = _send_request(settings, method, path, params=params, json=json)
    if response.status_code >= 400:
        raise HTTPException(status_code=response.status_code, detail=_response_detail(response))
    try:
        data = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="ymir_finance_bridge_invalid_response") from exc
    if not isinstance(data, dict):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="ymir_finance_bridge_invalid_response")
    return data


def _send_request(
    settings: RuntimeSettings,
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None,
    json: dict[str, Any] | None,
) -> httpx.Response:
    url = f"{settings.ymir_admin_base_url.rstrip('/')}{path}"
    headers = {"Authorization": f"Bearer {settings.ymir_api_token}"}
    try:
        return httpx.request(
            method,
            url,
            headers=headers,
            params=params,
            json=json,
            timeout=settings.ymir_request_timeout_seconds,
        )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="ymir_finance_bridge_unavailable") from exc


def _response_detail(response: httpx.Response) -> Any:
    try:
        body = response.json()
    except ValueError:
        return "ymir_finance_bridge_request_failed"
    if isinstance(body, dict) and "detail" in body:
        return body["detail"]
    return body or "ymir_finance_bridge_request_failed"
