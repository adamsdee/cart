from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import get_settings
from app.schemas.storefront import WooQuoteRequest
from app.services.coverage_workspace import list_storefront_area_rows
from app.services.storefront_woo_quotes import build_woo_quote

router = APIRouter(prefix="/api/v1/storefront", tags=["storefront"])


def _require_storefront_secret(authorization: str | None = Header(default=None, alias="Authorization")) -> None:
    expected_secret = get_settings().storefront_shared_secret
    if not expected_secret:
        return
    token = authorization.removeprefix("Bearer ").strip() if authorization and authorization.startswith("Bearer ") else None
    if token != expected_secret:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid storefront secret")


@router.post("/woo/quotes")
def storefront_woo_quotes(
    payload: WooQuoteRequest,
    db: Session = Depends(get_db),
    _: None = Depends(_require_storefront_secret),
) -> dict:
    # Release read connections before response validation needs another worker.
    with db:
        return build_woo_quote(db, payload)


@router.post("/quotes")
def storefront_quotes(
    payload: WooQuoteRequest,
    db: Session = Depends(get_db),
    _: None = Depends(_require_storefront_secret),
) -> dict:
    # Release read connections before response validation needs another worker.
    with db:
        return build_woo_quote(db, payload)


@router.get("/areas")
def storefront_areas(
    store_code: str,
    channel_code: str | None = None,
    state_code: str | None = None,
    db: Session = Depends(get_db),
    _: None = Depends(_require_storefront_secret),
) -> dict:
    rows = list_storefront_area_rows(db, store_code=store_code, state_code=state_code)
    return {
        "store_code": store_code,
        "channel_code": channel_code,
        "items": [
            {
                "option_code": row.option_code,
                "delivery_area_code": row.area_code,
                "city_name": row.city_name,
                "state_code": row.state_code,
                "state_name": row.state_name,
                "alias_texts": list(row.alias_texts),
                "visible": row.visible,
                "serviceable": row.serviceable,
                "resolution_posture": row.resolution_posture,
                "source": row.source,
                "reference_lga_code": row.reference_lga_code,
            }
            for row in rows
            if row.visible and row.serviceable and row.resolution_posture in {"explicit_area", "state_fallback", "zone_fallback"}
        ],
    }
