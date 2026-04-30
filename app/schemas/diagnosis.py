from pydantic import BaseModel


class TrendItem(BaseModel):
    metric: str = ""
    current: str = ""
    direction: str = ""  # "up" | "down" | "stable"
    assessment: str = ""


class ThreeDayDiagnosisResponse(BaseModel):
    three_day_score: int | None = None
    trends: list[TrendItem] = []
    good_signs: list[str] = []
    warning_signs: list[str] = []
    core_insight: str = ""
    actionable_suggestions: list[str] = []
    has_data: bool = False
    upgrade_prompt: str | None = None

    model_config = {"from_attributes": True}
