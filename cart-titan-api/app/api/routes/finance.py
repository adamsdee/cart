from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import require_any_permission, require_permission
from app.services.settlement_review import _request_ymir
from app.services.token_auth import AuthContext

from app.services.settlement_workspace import require_settlement_workspace

router = APIRouter(prefix="/finance", tags=["finance"], dependencies=[Depends(require_settlement_workspace)])
read = Depends(require_permission("settlement_status.read"))
review = Depends(require_permission("payment_verification.review"))
post = Depends(require_any_permission("refund.approve", "exception.manage"))


def _path(provider, reference, suffix=""):
    return (
        f"/internal/finance/settlements/{quote(provider, safe='')}/{quote(reference, safe='')}"
        + suffix
    )


def _params(merchant):
    return {"merchant_account_id": merchant} if merchant is not None else {}


@router.get("/settlements")
def finance_list_settlements(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status: str | None = None,
    search: str | None = None,
    auth: AuthContext = read,
):
    params = {"limit": limit, "offset": offset}
    if status:
        params["status"] = status
    if search:
        params["search"] = search
    return _request_ymir("GET", "/internal/finance/settlements", params=params)


@router.get("/settlement-accounts")
def account_checks(auth: AuthContext = read):
    return _request_ymir("GET", "/internal/finance/settlement-accounts")


@router.get("/settlements/{provider_code}/{settlement_reference}")
def finance_get_settlement(
    provider_code: str,
    settlement_reference: str,
    merchant_account_id: str | None = None,
    auth: AuthContext = read,
):
    return _request_ymir(
        "GET",
        _path(provider_code, settlement_reference),
        params=_params(merchant_account_id),
    )


@router.get("/settlements/{provider_code}/{settlement_reference}/payments")
def payments(
    provider_code: str,
    settlement_reference: str,
    merchant_account_id: str | None = None,
    search: str | None = None,
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = read,
):
    params = {**_params(merchant_account_id), "limit": limit, "offset": offset}
    if search:
        params["search"] = search
    return _request_ymir(
        "GET", _path(provider_code, settlement_reference, "/payments"), params=params
    )


@router.get("/settlements/{provider_code}/{settlement_reference}/bank-candidates")
def bank_candidates(
    provider_code: str,
    settlement_reference: str,
    merchant_account_id: str | None = None,
    search: str = "",
    auth: AuthContext = read,
):
    return _request_ymir(
        "GET",
        _path(provider_code, settlement_reference, "/bank-candidates"),
        params={**_params(merchant_account_id), "search": search},
    )


@router.post("/settlements/{provider_code}/{settlement_reference}/verify-bank")
def verify_bank(
    provider_code: str,
    settlement_reference: str,
    payload: dict[str, Any],
    merchant_account_id: str | None = None,
    auth: AuthContext = review,
):
    return _request_ymir(
        "POST",
        _path(provider_code, settlement_reference, "/verify-bank"),
        params=_params(merchant_account_id),
        json=payload,
        actor=auth,
    )


@router.get("/settlement-transactions/{transaction_id}/candidates")
def payment_candidates(transaction_id: str, search: str = "", auth: AuthContext = read):
    return _request_ymir(
        "GET",
        f"/internal/finance/settlement-transactions/{quote(transaction_id, safe='')}/candidates",
        params={"search": search},
    )


@router.post("/settlement-exceptions/{exception_id}/resolve")
def finance_resolve_settlement_exception(
    exception_id: str, payload: dict[str, Any], auth: AuthContext = review
):
    return _request_ymir(
        "POST",
        f"/internal/finance/settlement-exceptions/{quote(exception_id, safe='')}/resolve",
        json=payload,
        actor=auth,
    )


@router.post("/settlements/{provider_code}/{settlement_reference}/post-to-odoo")
def finance_post_settlement_to_odoo(
    provider_code: str,
    settlement_reference: str,
    payload: dict[str, Any],
    merchant_account_id: str | None = None,
    auth: AuthContext = post,
):
    return _request_ymir(
        "POST",
        _path(provider_code, settlement_reference, "/post-to-odoo"),
        params=_params(merchant_account_id),
        json=payload,
        actor=auth,
    )


@router.post("/settlements/{provider_code}/{settlement_reference}/posting-status")
def posting_status(
    provider_code: str,
    settlement_reference: str,
    merchant_account_id: str | None = None,
    auth: AuthContext = review,
):
    return _request_ymir(
        "POST",
        _path(provider_code, settlement_reference, "/posting-status"),
        params=_params(merchant_account_id),
        json={},
        actor=auth,
    )
