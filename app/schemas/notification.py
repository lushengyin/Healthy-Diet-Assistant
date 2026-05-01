import uuid
from datetime import datetime

from pydantic import BaseModel


class NotificationSettingsResponse(BaseModel):
    user_id: uuid.UUID
    record_reminder_enabled: bool
    daily_summary_enabled: bool
    weekly_report_enabled: bool

    model_config = {"from_attributes": True}


class NotificationSettingsUpdateRequest(BaseModel):
    record_reminder_enabled: bool | None = None
    daily_summary_enabled: bool | None = None
    weekly_report_enabled: bool | None = None


class NotificationLogResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    channel: str
    type: str
    title: str | None
    content: str
    is_read: bool
    send_status: str
    error_message: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
