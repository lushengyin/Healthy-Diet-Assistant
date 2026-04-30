import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession as AsyncSessionType

from app.ai.llm_provider import LLMProvider
from app.models.food_record import FoodRecord
from app.models.user import User

logger = logging.getLogger(__name__)

THREE_DAY_DIAGNOSIS_PROMPT = """你是一个专业的营养趋势分析师。请根据用户最近3天的饮食记录，分析饮食趋势和问题，只返回JSON。

用户目标：{goal}
用户信息：{user_info}

3日饮食记录：
{records_text}

请返回以下JSON结构：
{{
    "three_day_score": 0-100的综合趋势评分,
    "trends": [
        {{"metric": "热量", "current": "当前趋势描述", "direction": "up/down/stable", "assessment": "简短评价"}},
        {{"metric": "蛋白质", "current": "当前趋势描述", "direction": "up/down/stable", "assessment": "简短评价"}},
        {{"metric": "碳水", "current": "当前趋势描述", "direction": "up/down/stable", "assessment": "简短评价"}},
        {{"metric": "脂肪", "current": "当前趋势描述", "direction": "up/down/stable", "assessment": "简短评价"}}
    ],
    "good_signs": ["做得好的饮食信号，2-3条"],
    "warning_signs": ["需要关注的饮食信号，2-3条"],
    "core_insight": "核心洞察，一句话总结整体趋势和最需要改善的方向",
    "actionable_suggestions": ["2-3条具体可执行的改善建议"]
}}

分析要点：
- 关注3天的热量、蛋白质、碳水、脂肪摄入趋势变化
- 评估用餐规律性（是否三餐规律）
- 识别常见的饮食模式（如外卖偏好、零食习惯等）
- 对比用户目标（{goal}）给出针对性建议
- 语气鼓励、正向、非评判

请只返回JSON对象，不要包含任何其他内容。"""


def build_diagnosis_prompt(
    records_by_date: dict[str, list[dict[str, Any]]],
    user_profile: dict[str, Any],
) -> str:
    goal_labels: dict[str, str] = {
        "lose_fat": "减脂",
        "gain_muscle": "增肌",
        "maintain": "维持体重",
        "healthy_diet": "改善健康",
    }
    goal = goal_labels.get(user_profile.get("goal", ""), "保持健康")

    user_info_parts: list[str] = []
    if user_profile.get("gender"):
        user_info_parts.append(f"性别: {user_profile['gender']}")
    if user_profile.get("age"):
        user_info_parts.append(f"年龄: {user_profile['age']}岁")
    if user_profile.get("height_cm"):
        user_info_parts.append(f"身高: {user_profile['height_cm']}cm")
    if user_profile.get("weight_kg"):
        user_info_parts.append(f"体重: {user_profile['weight_kg']}kg")
    user_info = ", ".join(user_info_parts) if user_info_parts else "未设置"

    records_text = ""
    for day_key, records in sorted(records_by_date.items()):
        records_text += f"\n--- {day_key} ---\n"
        for r in records:
            foods_list = r.get("parsed_foods") or []
            if isinstance(foods_list, list):
                food_names = [f.get("name", "未知食物") for f in foods_list]
            else:
                food_names = []
            records_text += f"- {r['meal_type']}: {r['raw_text']}"
            if food_names:
                records_text += f" (解析: {', '.join(food_names)})"
            if r.get("calories_est"):
                records_text += f" [{r['calories_est']}kcal]"
            records_text += "\n"

    return THREE_DAY_DIAGNOSIS_PROMPT.format(
        goal=goal,
        user_info=user_info,
        records_text=records_text,
    )


class ThreeDayDiagnosisService:
    def __init__(self, provider: LLMProvider | None = None) -> None:
        self.provider = provider or LLMProvider()

    async def generate_diagnosis(
        self,
        user: User,
        db: AsyncSessionType,
    ) -> dict[str, Any]:
        """Generate a 3-day trend diagnosis. Returns result dict."""
        end_date = date.today()
        start_date = end_date - timedelta(days=3)

        start_dt = datetime(start_date.year, start_date.month, start_date.day, tzinfo=timezone.utc)
        # Use end_dt as the start of tomorrow to include all of today
        tomorrow = end_date + timedelta(days=1)
        end_dt = datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=timezone.utc)

        result = await db.execute(
            select(FoodRecord)
            .where(
                FoodRecord.user_id == user.id,
                FoodRecord.recorded_at >= start_dt,
                FoodRecord.recorded_at < end_dt,
            )
            .order_by(FoodRecord.recorded_at.asc())
        )
        records = result.scalars().all()

        # Group records by date
        records_by_date: dict[str, list[dict[str, Any]]] = {}
        for r in records:
            day_key = r.recorded_at.strftime("%Y-%m-%d") if r.recorded_at else "unknown"
            if day_key not in records_by_date:
                records_by_date[day_key] = []
            records_by_date[day_key].append({
                "meal_type": r.meal_type,
                "raw_text": r.raw_text,
                "parsed_foods": r.parsed_foods,
                "nutrition": r.nutrition,
                "calories_est": r.calories_est,
                "protein_est": r.protein_est,
                "carbs_est": r.carbs_est,
                "fat_est": r.fat_est,
                "fiber_est": r.fiber_est,
            })

        if len(records_by_date) < 3:
            return {
                "has_data": False,
                "reason": f"只有{len(records_by_date)}天有记录，需要至少3天",
            }

        # Build user profile
        profile_data: dict[str, Any] = {}
        if user.profile:
            profile_data = {
                "gender": user.profile.gender,
                "age": user.profile.age,
                "height_cm": user.profile.height_cm,
                "weight_kg": user.profile.weight_kg,
                "goal": user.profile.goal,
                "activity_level": user.profile.activity_level,
            }

        if not self.provider.is_configured:
            logger.warning("LLM not configured, cannot generate diagnosis")
            return {"has_data": False, "reason": "LLM not configured"}

        prompt = build_diagnosis_prompt(records_by_date, profile_data)

        # Try AI generation with retry
        content_data: dict[str, Any] | None = None

        for attempt, retry in enumerate([False, True]):
            try:
                raw = await self.provider.generate_json("three_day_diagnosis", prompt, retry=retry)
                ai_log = raw.get("_log")
                if ai_log:
                    from app.models.ai_call_log import AiCallLog

                    log_entry = AiCallLog(
                        user_id=user.id,
                        scene=str(ai_log.get("scene", "three_day_diagnosis")),
                        model_name=str(ai_log.get("model_name", "")),
                        prompt_tokens=ai_log.get("prompt_tokens"),
                        completion_tokens=ai_log.get("completion_tokens"),
                        latency_ms=ai_log.get("latency_ms"),
                        request_payload=ai_log.get("request_payload"),
                        response_payload=ai_log.get("response_payload"),
                        success=bool(ai_log.get("success", False)),
                        error_message=ai_log.get("error_message"),
                    )
                    db.add(log_entry)
                    await db.flush()

                result_data = {k: v for k, v in raw.items() if not k.startswith("_")}
                content_data = result_data
                break
            except Exception as e:
                logger.warning(f"AI diagnosis attempt {attempt + 1} failed: {e}")
                if attempt == 0:
                    continue

        if content_data is None:
            return {"has_data": False, "reason": "AI generation failed"}

        return {
            "has_data": True,
            "three_day_score": content_data.get("three_day_score"),
            "trends": content_data.get("trends", []),
            "good_signs": content_data.get("good_signs", []),
            "warning_signs": content_data.get("warning_signs", []),
            "core_insight": content_data.get("core_insight", ""),
            "actionable_suggestions": content_data.get("actionable_suggestions", []),
        }


class DiagnosisLock:
    """Redis-based lock to prevent duplicate diagnosis generation."""

    def __init__(self, redis: Any) -> None:
        self.redis = redis

    async def acquire(self, user_id: str) -> bool:
        key = f"diagnosis_lock:{user_id}"
        acquired = await self.redis.set(key, "1", nx=True, ex=60)  # 1 min TTL
        return bool(acquired)

    async def release(self, user_id: str) -> None:
        key = f"diagnosis_lock:{user_id}"
        await self.redis.delete(key)
