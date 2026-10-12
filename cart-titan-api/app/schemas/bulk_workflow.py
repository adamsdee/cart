from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Action = Literal['picked', 'ready', 'rework', 'assign', 'handover', 'pickup_arrival', 'locker_deposit', 'pickup_ready', 'pickup_complete', 'delivered']


class EligibilityRequest(BaseModel):
    order_operation_ids: list[UUID] = Field(min_length=1, max_length=250)


class ActionRequest(BaseModel):
    request_id: UUID
    expected_version: datetime
    note: str = Field(default='', max_length=2000)
    provider_code: str | None = Field(default=None, max_length=64)
    handover_reference: str | None = Field(default=None, max_length=255)
    actual_delivery_cost_amount: Decimal | None = Field(default=None, ge=0)
    estimated_delivery_cost_amount: Decimal | None = Field(default=None, ge=0)
    pickup_recipient: str | None = Field(default=None, max_length=255)
    pickup_accepted: bool = False
