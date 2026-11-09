from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.api.dependencies import require_permission
from app.services.settlement_review import (
    SettlementReviewBridgeUnavailable,
    get_settlement_detail,
    list_settlement_batches,
    post_settlement_to_odoo,
    resolve_settlement_exception,
)
from app.services.token_auth import AuthContext

router = APIRouter(prefix="/settlements", tags=["settlements"])

SettlementResolutionAction = Literal[
    "confirm_correct_match",
    "attach_missing_payment",
    "mark_refunded_reversed",
    "mark_external",
    "escalate",
]


class SettlementExceptionResolutionRequest(BaseModel):
    action: SettlementResolutionAction
    note: str = Field(min_length=3)


class SettlementPostToOdooRequest(BaseModel):
    closure_note: str | None = None


@router.get("")
def settlement_batches(
    provider: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=250),
    offset: int = Query(default=0, ge=0),
    _: AuthContext = Depends(require_permission("settlement_status.read")),
) -> dict[str, object]:
    try:
        return list_settlement_batches(
            provider=provider,
            status_filter=status_filter,
            search=search,
            limit=limit,
            offset=offset,
        )
    except SettlementReviewBridgeUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/exceptions/{exception_id}/resolve")
def settlement_exception_resolve(
    exception_id: str,
    payload: SettlementExceptionResolutionRequest,
    _: AuthContext = Depends(require_permission("settlement_status.read")),
) -> dict[str, object]:
    try:
        return resolve_settlement_exception(exception_id=exception_id, action=payload.action, note=payload.note)
    except SettlementReviewBridgeUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/{provider_code}/{settlement_reference}/post-to-odoo")
def settlement_post_to_odoo(
    provider_code: str,
    settlement_reference: str,
    payload: SettlementPostToOdooRequest,
    _: AuthContext = Depends(require_permission("settlement_status.read")),
) -> dict[str, object]:
    try:
        return post_settlement_to_odoo(
            provider_code=provider_code,
            settlement_reference=settlement_reference,
            closure_note=payload.closure_note,
        )
    except SettlementReviewBridgeUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.get("/{provider_code}/{settlement_reference}")
def settlement_detail(
    provider_code: str,
    settlement_reference: str,
    _: AuthContext = Depends(require_permission("settlement_status.read")),
) -> dict[str, object]:
    try:
        return get_settlement_detail(provider_code=provider_code, settlement_reference=settlement_reference)
    except SettlementReviewBridgeUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
