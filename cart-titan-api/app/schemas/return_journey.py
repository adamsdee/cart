from typing import Literal
from uuid import UUID
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class ReturnedItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    line_id: UUID
    received: int = Field(ge=0)
    damaged: int = Field(default=0, ge=0)


class ReturnJourneyRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    request_id: UUID
    expected_version: AwareDatetime
    expected_attempt: int = Field(ge=1)
    action: Literal['failed', 'receive', 'contents', 'redeliver', 'pickup', 'follow_up', 'refund_request', 'close']
    reason: str = Field(min_length=1, max_length=1000)
    physically_received: bool = False
    condition: Literal['intact', 'damaged', 'items_missing'] | None = None
    location: str | None = Field(default=None, max_length=255)
    items: list[ReturnedItem] | None = Field(default=None, max_length=250)
    pickup_route_code: str | None = Field(default=None, max_length=120)
    customer_confirmed: bool = False
    expected_follow_up_revision: int = Field(default=0, ge=0)
    owner_user_id: int | None = Field(default=None, gt=0)
    follow_up_at: AwareDatetime | None = None
