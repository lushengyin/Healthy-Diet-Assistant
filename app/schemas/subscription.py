import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class QuotaInfo(BaseModel):
    used: int = 0
    limit: int = 0
    remaining: int = 0


class SubscriptionStatusResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    plan: str
    status: str
    started_at: datetime
    expires_at: datetime | None = None
    quotas: dict[str, QuotaInfo] = Field(default_factory=dict)

    model_config = {"from_attributes": True}
