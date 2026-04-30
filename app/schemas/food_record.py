import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


MealType = Literal["breakfast", "lunch", "dinner", "snack"]


class FoodRecordCreate(BaseModel):
    raw_text: str = Field(..., max_length=500, description="Natural language meal description")
    meal_type: MealType
    recorded_at: datetime | None = None


class FoodRecordUpdate(BaseModel):
    raw_text: str | None = Field(None, max_length=500)
    meal_type: MealType | None = None


class FoodRecordFeedback(BaseModel):
    summary: str
    suggestion: str


class FoodRecordResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    meal_type: str
    raw_text: str
    parsed_foods: list[dict[str, Any]] | dict[str, Any] | None = None
    nutrition: dict[str, Any] | None = None
    calories_est: float | None = None
    protein_est: float | None = None
    carbs_est: float | None = None
    fat_est: float | None = None
    fiber_est: float | None = None
    health_score: float | None = None
    ai_confidence: float | None = None
    feedback: FoodRecordFeedback | None = None
    recorded_at: datetime
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class FoodRecordsByMealType(BaseModel):
    breakfast: list[FoodRecordResponse] = []
    lunch: list[FoodRecordResponse] = []
    dinner: list[FoodRecordResponse] = []
    snack: list[FoodRecordResponse] = []


class FoodRecordListResponse(BaseModel):
    items: list[FoodRecordResponse]
    total: int
    page: int
    page_size: int
