from typing import Any

from pydantic import BaseModel


class ParsedFoodItem(BaseModel):
    name: str
    amount: str | None = None
    calories_est: float | None = None
    protein_est: float | None = None
    carbs_est: float | None = None
    fat_est: float | None = None
    fiber_est: float | None = None
    tags: list[str] = []
    health_note: str | None = None


class TotalNutrition(BaseModel):
    calories: float = 0.0
    protein: float = 0.0
    carbs: float = 0.0
    fat: float = 0.0
    fiber: float = 0.0


class AIFeedback(BaseModel):
    summary: str
    suggestion: str


class FoodParserOutput(BaseModel):
    foods: list[ParsedFoodItem]
    total_nutrition: TotalNutrition
    feedback: AIFeedback
    confidence: float = 0.0
    need_clarification: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FoodParserOutput":
        """Parse and validate raw AI JSON output."""
        return cls.model_validate(data)
