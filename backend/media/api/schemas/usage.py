from datetime import datetime
from uuid import UUID
from pydantic import Field
from backend.shared.contracts.base import InputModel


class UsageInput(InputModel):
    tenant_id: UUID
    event_key: str = Field(min_length=1,max_length=128)
    camera_id: UUID | None = None
    occurred_at: datetime
    hot_delta_bytes: int = 0
    archive_delta_bytes: int = 0
    egress_bytes: int = Field(default=0,ge=0)
    policy_version: int = Field(ge=1)

