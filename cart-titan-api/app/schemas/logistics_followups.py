from typing import Literal
from uuid import UUID
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

class FollowUpRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    request_id: UUID
    expected_revision: int = Field(ge=0)
    owner_user_id: int | None = Field(default=None, gt=0)
    next_action: str = Field(min_length=1, max_length=1000)
    follow_up_at: AwareDatetime | None = None
    state: Literal['open','resolved'] = 'open'
    note: str | None = Field(default=None, max_length=1000)

