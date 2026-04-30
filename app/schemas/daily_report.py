import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class NutritionTarget(BaseModel):
    actual: float = 0.0
    target: float = 0.0
    unit: str = ""


class NutritionToday(BaseModel):
    calories: NutritionTarget = Field(default_factory=NutritionTarget)
    protein: NutritionTarget = Field(default_factory=NutritionTarget)
    carbs: NutritionTarget = Field(default_factory=NutritionTarget)
    fat: NutritionTarget = Field(default_factory=NutritionTarget)
    fiber: NutritionTarget = Field(default_factory=NutritionTarget)


class MealSummary(BaseModel):
    breakfast: list[str] = []
    lunch: list[str] = []
    dinner: list[str] = []
    snack: list[str] = []


class DailyReportContent(BaseModel):
    greeting: str = ""
    meal_summary: MealSummary = Field(default_factory=MealSummary)
    nutrition_today: NutritionToday = Field(default_factory=NutritionToday)
    highlights: list[str] = []
    concerns: list[str] = []
    score: int = 0
    score_change: int = 0
    tomorrow_tip: str = ""
    tone: str = "friendly"


class DailyReportGenerateResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    report_date: date
    score: int | None = None
    summary: dict[str, Any] | None = None
    nutrition: dict[str, Any] | None = None
    highlights: list[Any] | None = None
    concerns: list[Any] | None = None
    suggestions: list[Any] | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DailyReportResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    report_date: date
    score: int | None = None
    summary: dict[str, Any] | None = None
    nutrition: dict[str, Any] | None = None
    highlights: list[Any] | None = None
    concerns: list[Any] | None = None
    suggestions: list[Any] | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
