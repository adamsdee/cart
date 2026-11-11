"""Compatibility routes share the same Finance authority and evidence owner."""

from fastapi import APIRouter, Depends, Query, HTTPException

from app.api.dependencies import require_any_permission, require_permission
from app.api.routes.finance import _path, _params
from app.services.settlement_review import (
    _request_ymir,
    list_settlement_batches,
    get_settlement_detail,
    SettlementReviewBridgeUnavailable,
)
from app.services.token_auth import AuthContext

from app.services.settlement_workspace import require_settlement_workspace

router = APIRouter(prefix="/settlements", tags=["settlements"], dependencies=[Depends(require_settlement_workspace)])


@router.get("")
def settlement_batches(
    provider: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = None,
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(require_permission("settlement_status.read")),
):
    try:
        return list_settlement_batches(
            provider=provider,
            status_filter=status_filter,
            search=search,
            limit=limit,
            offset=offset,
        )
    except SettlementReviewBridgeUnavailable:
        raise HTTPException(503, "settlement_review_unavailable") from None


@router.get("/{provider_code}/{settlement_reference}")
def settlement_detail(
    provider_code: str,
    settlement_reference: str,
    merchant_account_id: str | None = None,
    auth: AuthContext = Depends(require_permission("settlement_status.read")),
):
    try:
        return get_settlement_detail(
            provider_code=provider_code,
            settlement_reference=settlement_reference,
            merchant_account_id=merchant_account_id,
        )
    except SettlementReviewBridgeUnavailable:
        raise HTTPException(503, "settlement_review_unavailable") from None


@router.post("/exceptions/{exception_id}/resolve")
def settlement_exception_resolve(
    exception_id: str,
    payload: dict,
    auth: AuthContext = Depends(require_permission("payment_verification.review")),
):
    from urllib.parse import quote

    return _request_ymir(
        "POST",
        f"/internal/finance/settlement-exceptions/{quote(exception_id,safe='')}/resolve",
        json=payload,
        actor=auth,
    )


@router.post("/{provider_code}/{settlement_reference}/post-to-odoo")
def settlement_post_to_odoo(
    provider_code: str,
    settlement_reference: str,
    payload: dict,
    merchant_account_id: str | None = None,
    auth: AuthContext = Depends(
        require_any_permission("refund.approve", "exception.manage")
    ),
):
    return _request_ymir(
        "POST",
        _path(provider_code, settlement_reference, "/post-to-odoo"),
        params=_params(merchant_account_id),
        json=payload,
        actor=auth,
    )
