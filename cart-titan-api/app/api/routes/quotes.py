from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_permission
from app.services.delivery_quote_runtime import resolve_runtime_quote
from app.services.token_auth import AuthContext

router = APIRouter(prefix="/delivery-quotes", tags=["delivery-quotes"])


@router.post("/resolve")
def resolve_delivery_quote(
    payload: dict,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("admin.settings")),
) -> dict:
    return resolve_runtime_quote(db, payload=payload)
