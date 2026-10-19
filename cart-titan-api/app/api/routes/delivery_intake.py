from typing import Literal
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
from app.api.dependencies import get_db, require_permission
from app.services.token_auth import AuthContext
from app.services.delivery_intake import (
    create_delivery,
    existing_delivery,
    fetch_sale,
    intake_areas,
)

router = APIRouter(
    prefix="/delivery-intake",
    tags=["deliveries"],
    dependencies=[Depends(require_permission("provider.assign"))],
)


class DeliveryIntakeRequest(BaseModel):
    source_ref: str = Field(pattern=r"^pos_order:[0-9]+$", max_length=80)
    revision: str = Field(min_length=64, max_length=64)
    origin: Literal["walk-in", "consultation"]
    goods_at_buybetter: Literal[True]
    area_code: str = Field(min_length=1, max_length=120)
    address_1: str = Field(min_length=3, max_length=255)
    address_2: str | None = Field(default=None, max_length=255)
    recipient_name: str | None = Field(default=None, max_length=255)
    recipient_phone: str | None = Field(default=None, max_length=80)

    @field_validator("address_1")
    @classmethod
    def nonblank_address(cls, value):
        if len(value.strip()) < 3:
            raise ValueError("Enter the delivery street address")
        return value.strip()


@router.get("/sale")
def lookup_sale(
    reference: str = Query(min_length=3, max_length=160), db: Session = Depends(get_db)
):
    sale = fetch_sale(reference)
    existing = existing_delivery(db, sale["source_ref"])
    return {**sale, "existing_order_id": str(existing.id) if existing else None}


@router.get("/areas")
def areas(db: Session = Depends(get_db)):
    return {"items": intake_areas(db)}


@router.post("")
def intake(
    payload: DeliveryIntakeRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("provider.assign")),
):
    return {"order_operation_id": str(create_delivery(db, auth=auth, payload=payload))}
