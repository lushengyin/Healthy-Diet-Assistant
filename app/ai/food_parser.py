import logging
from typing import Any

from app.ai.llm_provider import LLMProvider
from app.schemas.ai_response import FoodParserOutput

logger = logging.getLogger(__name__)


def build_food_parser_prompt(raw_text: str, meal_type: str) -> str:
    meal_types = {
        "breakfast": "早餐",
        "lunch": "午餐",
        "dinner": "晚餐",
        "snack": "加餐",
    }
    meal_label = meal_types.get(meal_type, "正餐")

    return f"""分析以下{meal_label}记录，返回JSON：

饮食描述：{raw_text}

要求：
1. foods数组每个元素包含：name(食物名), amount(份量,如"1碗"), calories_est(估算千卡), protein_est(克), carbs_est(克), fat_est(克), fiber_est(克), tags(标签数组), health_note(简短健康提示,可选)
2. total_nutrition: 汇总calories/protein/carbs/fat/fiber
3. feedback: summary(1-2句总结), suggestion(1条改进建议)
4. confidence: 0.0-1.0的分析置信度
5. need_clarification: 如果描述太模糊无法分析则为true

请只返回JSON对象。"""


class FoodParserService:
    def __init__(self, provider: LLMProvider | None = None) -> None:
        self.provider = provider or LLMProvider()

    async def parse(self, raw_text: str, meal_type: str) -> dict[str, Any]:
        """
        Parse food description text via AI.

        Returns a dict with:
          - parsed_foods: list of food item dicts (or None)
          - nutrition: dict with calories/protein/carbs/fat/fiber + feedback (or None)
          - flat fields: calories_est, protein_est, carbs_est, fat_est, fiber_est,
            health_score, ai_confidence
          - ai_log: dict for logging (or None)
          - ai_success: bool
        """
        if not self.provider.is_configured:
            logger.info("LLM not configured, skipping AI parsing")
            return self._empty_result()

        prompt = build_food_parser_prompt(raw_text, meal_type)

        log_entry: dict[str, Any] | None = None

        # First attempt
        result = await self._try_parse(prompt)
        if result:
            ai_log = result.get("_log")
            if ai_log:
                log_entry = ai_log

            validated = self._validate_output(result)
            if validated:
                return {**validated, "ai_log": log_entry, "ai_success": True}

        # Retry once
        retry_result = await self._try_parse(prompt, retry=True)
        retry_log = retry_result.get("_log") if retry_result else None
        if retry_log:
            log_entry = retry_log

        if retry_result:
            validated = self._validate_output(retry_result)
            if validated:
                return {**validated, "ai_log": log_entry, "ai_success": True}

        # Fallback: raw text only
        logger.warning("AI parsing failed after retry, storing raw text only")
        return {**self._empty_result(), "ai_log": log_entry, "ai_success": False}

    async def _try_parse(self, prompt: str, retry: bool = False) -> dict[str, Any] | None:
        try:
            return await self.provider.generate_json("food_parser", prompt, retry=retry)
        except Exception as e:
            logger.warning(f"AI call failed: {e}")
            return None

    @staticmethod
    def _validate_output(data: dict[str, Any]) -> dict[str, Any] | None:
        result = data.copy()
        result.pop("_log", None)

        try:
            parsed = FoodParserOutput.model_validate(result)
        except Exception:
            return None

        total = parsed.total_nutrition
        nutrition = {
            "calories": total.calories,
            "protein": total.protein,
            "carbs": total.carbs,
            "fat": total.fat,
            "fiber": total.fiber,
            "feedback": {
                "summary": parsed.feedback.summary,
                "suggestion": parsed.feedback.suggestion,
            },
        }

        foods = [f.model_dump(exclude_none=True) for f in parsed.foods]

        return {
            "parsed_foods": foods if foods else None,
            "nutrition": nutrition,
            "calories_est": total.calories or None,
            "protein_est": total.protein or None,
            "carbs_est": total.carbs or None,
            "fat_est": total.fat or None,
            "fiber_est": total.fiber or None,
            "health_score": None,
            "ai_confidence": parsed.confidence,
        }

    @staticmethod
    def _empty_result() -> dict[str, Any]:
        return {
            "parsed_foods": None,
            "nutrition": None,
            "calories_est": None,
            "protein_est": None,
            "carbs_est": None,
            "fat_est": None,
            "fiber_est": None,
            "health_score": None,
            "ai_confidence": None,
            "ai_log": None,
            "ai_success": False,
        }
