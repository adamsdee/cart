from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.api.dependencies import require_any_permission, require_permission
from app.services.settlement_review import (
    get_settlement,
    list_settlements,
    post_settlement_to_odoo,
    resolve_settlement_exception,
)
from app.services.token_auth import AuthContext

router = APIRouter(prefix="/finance", tags=["finance"])


@router.get("/settlements")
def finance_list_settlements(
    limit: int = 50,
    offset: int = 0,
    status: str | None = None,
    auth: AuthContext = Depends(require_permission("settlement_status.read")),
) -> dict[str, Any]:
    return list_settlements(limit=limit, offset=offset, status_filter=status)


@router.get("/settlements/{provider_code}/{settlement_reference}")
def finance_get_settlement(
    provider_code: str,
    settlement_reference: str,
    auth: AuthContext = Depends(require_permission("settlement_status.read")),
) -> dict[str, Any]:
    return get_settlement(provider_code, settlement_reference)


@router.post("/settlement-exceptions/{exception_id}/resolve")
def finance_resolve_settlement_exception(
    exception_id: str,
    payload: dict[str, Any],
    auth: AuthContext = Depends(require_permission("payment_verification.review")),
) -> dict[str, Any]:
    return resolve_settlement_exception(exception_id, payload)


@router.post("/settlements/{provider_code}/{settlement_reference}/post-to-odoo")
def finance_post_settlement_to_odoo(
    provider_code: str,
    settlement_reference: str,
    payload: dict[str, Any] | None = None,
    auth: AuthContext = Depends(require_any_permission("refund.approve", "exception.manage")),
) -> dict[str, Any]:
    return post_settlement_to_odoo(provider_code, settlement_reference, payload)
