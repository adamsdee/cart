from __future__ import annotations

from typing import Any
import hashlib
import json as jsonlib
import time

from app.services.token_auth import AuthContext, _encode_signed_payload

import httpx
from fastapi import HTTPException, status

from app.config import RuntimeSettings, get_settings
from app.services.settlement_workspace import require_settlement_workspace


class SettlementReviewBridgeUnavailable(Exception):
    pass


def list_settlements(*, limit: int, offset: int, status_filter: str | None = None) -> dict[str, Any]:
    params: dict[str, Any] = {"limit": limit, "offset": offset}
    if status_filter:
        params["status"] = status_filter
    return _request_ymir("GET", "/internal/finance/settlements", params=params)


def get_settlement(provider_code: str, settlement_reference: str) -> dict[str, Any]:
    return _request_ymir("GET", f"/internal/finance/settlements/{provider_code}/{settlement_reference}")


def resolve_settlement_exception(
    exception_id: str,
    payload: dict[str, Any] | None = None,
    *,
    action: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    if action is not None:
        return _ymir_post(
            f"/internal/finance/settlement-exceptions/{exception_id}/resolve",
            payload={"action": action, "note": note},
        )
    return _request_ymir("POST", f"/internal/finance/settlement-exceptions/{exception_id}/resolve", json=payload or {})


def post_settlement_to_odoo(
    provider_code: str,
    settlement_reference: str,
    payload: dict[str, Any] | None = None,
    *,
    closure_note: str | None = None,
) -> dict[str, Any]:
    path = f"/internal/finance/settlements/{provider_code}/{settlement_reference}/post-to-odoo"
    if closure_note is not None:
        return _ymir_post(path, payload={"closure_note": closure_note})
    return _request_ymir("POST", path, json=payload or {})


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


def get_settlement_detail(*, provider_code: str, settlement_reference: str, merchant_account_id: str | None = None) -> dict[str, Any]:
    from urllib.parse import quote
    return _ymir_get(f"/internal/finance/settlements/{quote(provider_code, safe='')}/{quote(settlement_reference, safe='')}", params={"merchant_account_id": merchant_account_id} if merchant_account_id is not None else {})


def _request_ymir(method: str, path: str, *, params: dict[str, Any] | None = None, json: dict[str, Any] | None = None, actor: AuthContext | None = None) -> dict[str, Any]:
    require_settlement_workspace()
    settings = get_settings()
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="ymir_finance_bridge_unconfigured")

    response = _send_request(settings, method, path, params=params, json=json, actor=actor)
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
    actor: AuthContext | None = None,
) -> httpx.Response:
    require_settlement_workspace()
    url = f"{settings.ymir_admin_base_url.rstrip('/')}{path}"
    headers = {"Authorization": f"Bearer {settings.ymir_api_token}"}
    body = jsonlib.dumps(json, separators=(",", ":"), ensure_ascii=False).encode() if json is not None else b""
    if actor is not None:
        permissions = []
        if "payment_verification.review" in actor.permissions:
            permissions.append("settlement.review")
        if {"refund.approve", "exception.manage"}.intersection(actor.permissions):
            permissions.append("settlement.post")
        query = str(httpx.QueryParams(params or {}))
        target = path + ("?" + query if query else "")
        headers["X-Settlement-Actor"] = _encode_signed_payload({
            "user_id": actor.user_id, "email": actor.email, "permissions": permissions,
            "exp": int(time.time()) + 60, "method": method.upper(), "path": target,
            "body_sha256": hashlib.sha256(body).hexdigest(),
        }, settings.ymir_api_token)
    if json is not None:
        headers["Content-Type"] = "application/json"
    try:
        return httpx.request(
            method,
            url,
            headers=headers,
            params=params,
            content=body if json is not None else None,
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


def _ymir_get(path: str, *, params: dict[str, Any]) -> dict[str, Any]:
    require_settlement_workspace()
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
    require_settlement_workspace()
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
