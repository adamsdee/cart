from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_permission
from app.schemas.operations import WooCartTitanParityResponse
from app.services.quote_audit_workspace import get_quote_audit_detail, list_quote_audits
from app.services.token_auth import AuthContext
from app.services.woo_cart_titan_parity import build_woo_cart_titan_parity_report

router = APIRouter(prefix="/diagnostics", tags=["diagnostics"])


@router.get("/quote-audits")
def diagnostics_list_quote_audits(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    mismatch_only: bool = Query(default=False),
    status_code: str | None = Query(default=None),
    store_code: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("view_cart_titan_diagnostics")),
) -> dict:
    return list_quote_audits(
        db,
        limit=limit,
        offset=offset,
        mismatch_only=mismatch_only,
        status_code=status_code,
        store_code=store_code,
    )


@router.get("/quote-audits/{audit_id}")
def diagnostics_get_quote_audit(
    audit_id: str,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("view_cart_titan_diagnostics")),
) -> dict:
    return get_quote_audit_detail(db, audit_id)


@router.get("/woo-cart-titan-parity", response_model=WooCartTitanParityResponse)
def diagnostics_get_woo_cart_titan_parity(
    lookback_hours: int = Query(default=24, ge=1, le=168),
    limit: int = Query(default=200, ge=1, le=1000),
    auto_replay_missing: bool = Query(default=True),
    auto_replay_status_drift: bool = Query(default=True),
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("view_cart_titan_diagnostics")),
) -> WooCartTitanParityResponse:
    return build_woo_cart_titan_parity_report(
        db,
        lookback_hours=lookback_hours,
        limit=limit,
        auto_replay_missing=auto_replay_missing,
        auto_replay_status_drift=auto_replay_status_drift,
    )
