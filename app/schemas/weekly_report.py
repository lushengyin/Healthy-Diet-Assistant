import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel


class WeeklyTrendItem(BaseModel):
    metric: str = ""
    current: str = ""
    last_week: str = ""
    direction: str = ""  # "up" | "down" | "stable"
    assessment: str = ""


class WeeklyHabit(BaseModel):
    habit: str = ""
    detail: str = ""
    suggestion: str = ""  # Only for bad_habits
    encourage: str = ""  # Only for good_habits


class WeeklyReportContent(BaseModel):
    weekly_score: int = 0
    weekly_score_change: int = 0
    trends: list[WeeklyTrendItem] = []
    good_habits: list[WeeklyHabit] = []
    bad_habits: list[WeeklyHabit] = []
    core_insight: str = ""
    next_week_suggestions: list[str] = []
    recommended_recipes: list[dict[str, Any]] = []


class WeeklyReportResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    week_start: date
    week_end: date
    score: int | None = None
    content: dict[str, Any] | None = None
    markdown: str | None = None
    is_pro_only: bool = True
    has_data: bool = True
    upgrade_prompt: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
