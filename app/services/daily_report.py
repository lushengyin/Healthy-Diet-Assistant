import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession as AsyncSessionType

from app.ai.llm_provider import LLMProvider
from app.models.daily_report import DailyReport
from app.models.food_record import FoodRecord
from app.models.user import User

logger = logging.getLogger(__name__)


def build_daily_report_prompt(
    records_data: list[dict[str, Any]],
    user_profile: dict[str, Any],
    today: date,
    yesterday_score: int | None,
) -> str:
    goal_labels: dict[str, str] = {
        "lose_fat": "减脂",
        "gain_muscle": "增肌",
        "maintain": "维持体重",
        "healthy_diet": "改善健康",
    }
    goal = goal_labels.get(user_profile.get("goal", ""), "保持健康")

    records_text = ""
    for r in records_data:
        foods_list = r.get("parsed_foods") or []
        food_names = [f.get("name", "未知食物") for f in foods_list] if isinstance(foods_list, list) else []
        records_text += f"- {r['meal_type']}: {r['raw_text']} (食物: {', '.join(food_names)})\n"

    score_context = ""
    if yesterday_score is not None:
        score_context = f"昨天的饮食评分为{yesterday_score}分。请给出今天的score_change（今天分数-昨天分数）。"
    else:
        score_context = "这是第一次评估，score_change设为0。"

    return f"""你是一个专业的营养分析助手。请根据用户今天的饮食记录和健康目标进行分析，只返回JSON。

用户目标：{goal}
用户信息：{user_profile}

今日饮食记录：
{records_text}

{score_context}

请返回以下JSON结构：
{{
    "greeting": "亲切问候，包含日期或时间",
    "meal_summary": {{"breakfast": ["食物摘要"], "lunch": ["食物摘要"], "dinner": ["食物摘要"], "snack": ["食物摘要"]}},
    "nutrition_today": {{
        "calories": {{"actual": 总千卡, "target": 目标值, "unit": "kcal"}},
        "protein": {{"actual": 总克数, "target": 目标值, "unit": "g"}},
        "carbs": {{"actual": 总克数, "target": 目标值, "unit": "g"}},
        "fat": {{"actual": 总克数, "target": 目标值, "unit": "g"}},
        "fiber": {{"actual": 总克数, "target": 20, "unit": "g"}}
    }},
    "highlights": ["今日饮食中做得好的点"],
    "concerns": ["需要关注的问题"],
    "score": 0-100的综合评分,
    "score_change": 与昨日比的变化（整数），第一次评估为0,
    "tomorrow_tip": "明天一个切实可行的改善建议",
    "tone": "friendly"
}}

目标值参考（减脂用户）：
- 热量: 男性2000/女性1600kcal左右，可根据实际年龄和活动量调整
- 蛋白质: 1.2-1.6g/kg体重
- 碳水: 40-50%总热量
- 脂肪: 20-30%总热量
- 纤维: 每天20g以上

请只返回JSON对象，不要包含任何其他内容。"""


class DailyReportService:
    def __init__(self, provider: LLMProvider | None = None) -> None:
        self.provider = provider or LLMProvider()

    async def generate_report(
        self,
        user: User,
        db: AsyncSessionType,
        target_date: date | None = None,
    ) -> dict[str, Any]:
        """Generate a daily report for a user. Returns result dict with status info."""
        report_date = target_date or date.today()

        # Get food records for the target date
        start_of_day = datetime(report_date.year, report_date.month, report_date.day, tzinfo=timezone.utc)
        end_of_day = start_of_day + timedelta(days=1)

        result = await db.execute(
            select(FoodRecord)
            .where(
                FoodRecord.user_id == user.id,
                FoodRecord.recorded_at >= start_of_day,
                FoodRecord.recorded_at < end_of_day,
            )
            .order_by(FoodRecord.recorded_at.asc())
        )
        records = result.scalars().all()

        if not records:
            return {"generated": False, "reason": "No food records for today"}

        # Get yesterday's score for comparison
        yesterday = report_date - timedelta(days=1)
        yesterday_result = await db.execute(
            select(DailyReport.score).where(
                DailyReport.user_id == user.id,
                DailyReport.report_date == yesterday,
            )
        )
        yesterday_score = yesterday_result.scalar_one_or_none()

        # Build records data for prompt
        records_data: list[dict[str, Any]] = []
        for r in records:
            records_data.append({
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
            logger.warning("LLM not configured, cannot generate daily report")
            return {"generated": False, "reason": "LLM not configured"}

        prompt = build_daily_report_prompt(records_data, profile_data, report_date, yesterday_score)

        # Try AI generation with retry
        ai_log: dict[str, Any] | None = None
        content_data: dict[str, Any] | None = None

        for attempt, retry in enumerate([False, True]):
            try:
                raw = await self.provider.generate_json("daily_report", prompt, retry=retry)
                ai_log = raw.get("_log")
                if ai_log:
                    # Log AI call
                    from app.models.ai_call_log import AiCallLog
                    log_entry = AiCallLog(
                        user_id=user.id,
                        scene=str(ai_log.get("scene", "daily_report")),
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

                # Remove the _log key before storing
                result_data = {k: v for k, v in raw.items() if not k.startswith("_")}
                content_data = result_data
                break
            except Exception as e:
                logger.warning(f"AI daily report attempt {attempt + 1} failed: {e}")
                if attempt == 0:
                    continue

        if content_data is None:
            return {"generated": False, "reason": "AI generation failed"}

        # Upsert the report
        existing = await db.execute(
            select(DailyReport).where(
                DailyReport.user_id == user.id,
                DailyReport.report_date == report_date,
            )
        )
        report = existing.scalar_one_or_none()

        score = content_data.get("score", 0)
        greeting = content_data.get("greeting", "")
        meal_summary = content_data.get("meal_summary", {})
        nutrition_today = content_data.get("nutrition_today", {})
        highlights = content_data.get("highlights", [])
        concerns = content_data.get("concerns", [])
        tomorrow_tip = content_data.get("tomorrow_tip", "")
        score_change = content_data.get("score_change", 0)
        tone = content_data.get("tone", "friendly")

        if report:
            report.score = score
            report.summary = {
                "greeting": greeting,
                "meal_summary": meal_summary,
            }
            report.nutrition = nutrition_today
            report.highlights = highlights
            report.concerns = concerns
            report.suggestions = [
                {"text": tomorrow_tip},
                {"score_change": score_change, "tone": tone},
            ]
        else:
            report = DailyReport(
                user_id=user.id,
                report_date=report_date,
                score=score,
                summary={
                    "greeting": greeting,
                    "meal_summary": meal_summary,
                },
                nutrition=nutrition_today,
                highlights=highlights,
                concerns=concerns,
                suggestions=[
                    {"text": tomorrow_tip},
                    {"score_change": score_change, "tone": tone},
                ],
            )
            db.add(report)

        await db.flush()
        await db.refresh(report)

        return {"generated": True, "report": report}


class DailyReportLock:
    """Redis-based lock to prevent duplicate report generation."""

    def __init__(self, redis: Any) -> None:
        self.redis = redis

    async def acquire(self, user_id: str, report_date: date) -> bool:
        key = f"report_lock:{user_id}:{report_date.isoformat()}"
        acquired = await self.redis.set(key, "1", nx=True, ex=300)  # 5 min TTL
        return bool(acquired)

    async def release(self, user_id: str, report_date: date) -> None:
        key = f"report_lock:{user_id}:{report_date.isoformat()}"
        await self.redis.delete(key)
