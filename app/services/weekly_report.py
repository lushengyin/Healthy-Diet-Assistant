import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession as AsyncSessionType

from app.ai.llm_provider import LLMProvider
from app.models.food_record import FoodRecord
from app.models.user import User
from app.models.weekly_report import WeeklyReport

logger = logging.getLogger(__name__)

WEEKLY_REPORT_PROMPT = """你是一个专业的营养分析师。请根据用户最近一周的饮食记录，生成综合周报分析，只返回JSON。

用户目标：{goal}
用户信息：{user_info}
本周日期范围：{week_start} 至 {week_end}
上周评分：{last_week_score}

本周饮食记录：
{records_text}

请返回以下JSON结构：
{{
    "weekly_score": 0-100的综合周评分,
    "weekly_score_change": 与上周比的变化（整数），无上周数据则为0,
    "trends": [
        {{"metric": "热量", "current": "本周描述", "last_week": "上周描述", "direction": "up/down/stable", "assessment": "简短评价"}},
        {{"metric": "蛋白质", "current": "本周描述", "last_week": "上周描述", "direction": "up/down/stable", "assessment": "简短评价"}},
        {{"metric": "碳水", "current": "本周描述", "last_week": "上周描述", "direction": "up/down/stable", "assessment": "简短评价"}},
        {{"metric": "脂肪", "current": "本周描述", "last_week": "上周描述", "direction": "up/down/stable", "assessment": "简短评价"}}
    ],
    "good_habits": [
        {{"habit": "好习惯名称", "detail": "具体情况描述", "encourage": "鼓励话语"}}
    ],
    "bad_habits": [
        {{"habit": "需要改善的习惯", "detail": "具体情况描述", "suggestion": "改善建议"}}
    ],
    "core_insight": "核心洞察，一句话总结本周饮食整体情况和最需改善的方向",
    "next_week_suggestions": ["2-3条下周一针见血的建议"],
    "recommended_recipes": [
        {{"name": "推荐菜名", "reason": "推荐理由", "meal_type": "早/午/晚/加餐"}}
    ]
}}

分析要点：
- 对比上周和本周的热量、蛋白质、碳水、脂肪趋势
- 识别好的饮食习惯并鼓励
- 发现需要改善的习惯并给出具体建议
- 推荐食谱要贴合用户的外卖/日常饮食场景，不要太复杂
- 语气鼓励、正向、非评判

请只返回JSON对象，不要包含任何其他内容。"""


def _get_monday_of_week(target_date: date) -> date:
    """Return the Monday of the week containing target_date."""
    return target_date - timedelta(days=target_date.weekday())


def _get_sunday_of_week(monday: date) -> date:
    """Return the Sunday of the week starting on monday."""
    return monday + timedelta(days=6)


def build_weekly_report_prompt(
    records_data: list[dict[str, Any]],
    user_profile: dict[str, Any],
    week_start: date,
    week_end: date,
    last_week_score: int | None,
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
    for r in records_data:
        foods_list = r.get("parsed_foods") or []
        if isinstance(foods_list, list):
            food_names = [f.get("name", "未知食物") for f in foods_list]
        else:
            food_names = []
        records_text += f"- {r['recorded_date']} {r['meal_type']}: {r['raw_text']}"
        if food_names:
            records_text += f" ({', '.join(food_names)})"
        if r.get("calories_est"):
            records_text += f" [{r['calories_est']}kcal]"
        records_text += "\n"

    last_score_text = str(last_week_score) if last_week_score is not None else "无上周数据"

    return WEEKLY_REPORT_PROMPT.format(
        goal=goal,
        user_info=user_info,
        week_start=str(week_start),
        week_end=str(week_end),
        last_week_score=last_score_text,
        records_text=records_text,
    )


class WeeklyReportService:
    def __init__(self, provider: LLMProvider | None = None) -> None:
        self.provider = provider or LLMProvider()

    async def generate_report(
        self,
        user: User,
        db: AsyncSessionType,
    ) -> dict[str, Any]:
        """Generate a weekly report for the current week. Returns result dict."""
        today = date.today()
        week_start = _get_monday_of_week(today)
        week_end = _get_sunday_of_week(week_start)

        # Get food records for the current week
        start_dt = datetime(week_start.year, week_start.month, week_start.day, tzinfo=timezone.utc)
        tomorrow = today + timedelta(days=1)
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

        if not records:
            return {"generated": False, "reason": "No food records for this week"}

        # Get last week's score for comparison
        last_week_start = week_start - timedelta(days=7)
        last_week_result = await db.execute(
            select(WeeklyReport.score).where(
                WeeklyReport.user_id == user.id,
                WeeklyReport.week_start == last_week_start,
            )
        )
        last_week_score = last_week_result.scalar_one_or_none()

        # Build records data
        records_data: list[dict[str, Any]] = []
        for r in records:
            records_data.append({
                "recorded_date": r.recorded_at.strftime("%Y-%m-%d") if r.recorded_at else "",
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
            logger.warning("LLM not configured, cannot generate weekly report")
            return {"generated": False, "reason": "LLM not configured"}

        prompt = build_weekly_report_prompt(
            records_data, profile_data, week_start, week_end, last_week_score
        )

        # Try AI generation with retry
        content_data: dict[str, Any] | None = None

        for attempt, retry_enabled in enumerate([False, True]):
            try:
                raw = await self.provider.generate_json("weekly_report", prompt, retry=retry_enabled)
                ai_log = raw.get("_log")
                if ai_log:
                    from app.models.ai_call_log import AiCallLog

                    log_entry = AiCallLog(
                        user_id=user.id,
                        scene=str(ai_log.get("scene", "weekly_report")),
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
                logger.warning(f"AI weekly report attempt {attempt + 1} failed: {e}")
                if attempt == 0:
                    continue

        if content_data is None:
            return {"generated": False, "reason": "AI generation failed"}

        # Upsert the report
        existing = await db.execute(
            select(WeeklyReport).where(
                WeeklyReport.user_id == user.id,
                WeeklyReport.week_start == week_start,
            )
        )
        report = existing.scalar_one_or_none()

        if report:
            report.score = content_data.get("weekly_score")
            report.content = content_data
            report.week_end = week_end
        else:
            report = WeeklyReport(
                user_id=user.id,
                week_start=week_start,
                week_end=week_end,
                score=content_data.get("weekly_score"),
                content=content_data,
                is_pro_only=True,
            )
            db.add(report)

        await db.flush()
        await db.refresh(report)

        return {"generated": True, "report": report}


class WeeklyReportLock:
    """Redis-based lock to prevent duplicate weekly report generation."""

    def __init__(self, redis: Any) -> None:
        self.redis = redis

    async def acquire(self, user_id: str, week_start: date) -> bool:
        key = f"weekly_report_lock:{user_id}:{week_start.isoformat()}"
        acquired = await self.redis.set(key, "1", nx=True, ex=600)  # 10 min TTL
        return bool(acquired)

    async def release(self, user_id: str, week_start: date) -> None:
        key = f"weekly_report_lock:{user_id}:{week_start.isoformat()}"
        await self.redis.delete(key)
