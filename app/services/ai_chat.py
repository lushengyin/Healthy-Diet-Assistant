import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession as AsyncSessionType

from app.ai.llm_provider import LLMProvider
from app.models.food_record import FoodRecord
from app.models.user import User

logger = logging.getLogger(__name__)


def build_chat_context(
    user: User,
    question: str,
    today_records: list[dict[str, Any]],
    recent_dates: list[str],
) -> str:
    """Build the chat prompt with user context for AI diet coaching."""
    profile = user.profile
    profile_text = ""
    if profile:
        parts = []
        if profile.goal:
            goal_map = {
                "lose_fat": "减脂",
                "gain_muscle": "增肌",
                "maintain": "维持体重",
                "healthy_diet": "改善健康",
            }
            parts.append(f"目标：{goal_map.get(profile.goal, profile.goal)}")
        if profile.gender:
            gender_map = {"male": "男", "female": "女"}
            parts.append(f"性别：{gender_map.get(profile.gender, profile.gender)}")
        if profile.age:
            parts.append(f"年龄：{profile.age}岁")
        if profile.height_cm:
            parts.append(f"身高：{profile.height_cm}cm")
        if profile.weight_kg:
            parts.append(f"体重：{profile.weight_kg}kg")
        if profile.activity_level:
            activity_map = {
                "sedentary": "久坐少动",
                "lightly_active": "轻度活动",
                "moderately_active": "中度活动",
                "very_active": "高度活跃",
                "extra_active": "专业运动",
            }
            parts.append(f"活动量：{activity_map.get(profile.activity_level, profile.activity_level)}")
        if profile.allergies:
            parts.append(f"过敏：{', '.join(str(k) for k in profile.allergies.keys())}")
        if profile.preferences:
            parts.append(f"偏好：{', '.join(str(k) for k in profile.preferences.keys())}")
        profile_text = "；".join(parts)

    today_text = ""
    if today_records:
        items = []
        for r in today_records:
            meal_type_map = {
                "breakfast": "早餐",
                "lunch": "午餐",
                "dinner": "晚餐",
                "snack": "加餐",
            }
            mt = meal_type_map.get(r.get("meal_type", ""), r.get("meal_type", ""))
            raw = r.get("raw_text", "")
            cal = r.get("calories_est", 0)
            items.append(f"- {mt}：{raw}（约{cal}kcal）")
        today_text = "\n".join(items)

    recent_text = ""
    if recent_dates:
        recent_text = f"最近有记录的日期：{', '.join(recent_dates)}"

    return f"""用户提问：{question}

【用户信息】
{profile_text or "暂无详细信息"}

【今日饮食记录】
{today_text or "今日暂无记录"}

【近期记录概况】
{recent_text or "暂无近期记录"}"""


def build_chat_prompt(context: str) -> str:
    """Build the final prompt for the AI chat model."""
    return f"""{context}

请以「小谷」的身份回答用户的问题。你是用户的私人饮食教练，语气温暖、鼓励、专业。

要求：
- 回答简洁实用，控制在150字以内
- 基于用户的实际饮食数据给出个性化建议
- 如果问题与用户今日饮食直接相关，related_to_today设为true
- 如果问题涉及医疗建议（如疾病饮食、药物相互作用），在disclaimer中注明"此为营养建议，涉及医疗问题请咨询专业医生"
- 不推荐极端节食、断食等不健康方式
- 用"你"称呼用户

返回JSON格式：{{"answer": "回答内容", "related_to_today": true/false, "disclaimer": "免责声明或null"}}"""


class AIChatService:
    """Handles AI-powered diet coaching chat."""

    def __init__(self, llm: LLMProvider | None = None) -> None:
        self._llm = llm

    @property
    def llm(self) -> LLMProvider:
        if self._llm is None:
            self._llm = LLMProvider()
        return self._llm

    async def get_today_records(
        self, db: AsyncSessionType, user_id: str
    ) -> list[dict[str, Any]]:
        today = date.today()
        start = datetime(today.year, today.month, today.day, tzinfo=timezone.utc)
        end = datetime(
            today.year, today.month, today.day, 23, 59, 59, 999999, tzinfo=timezone.utc
        )
        result = await db.execute(
            select(FoodRecord)
            .where(
                FoodRecord.user_id == user_id,
                FoodRecord.recorded_at >= start,
                FoodRecord.recorded_at <= end,
            )
            .order_by(FoodRecord.recorded_at.desc())
        )
        records = result.scalars().all()
        return [
            {
                "meal_type": r.meal_type,
                "raw_text": r.raw_text,
                "calories_est": r.calories_est,
                "protein_est": r.protein_est,
                "carbs_est": r.carbs_est,
                "fat_est": r.fat_est,
            }
            for r in records
        ]

    async def get_recent_dates(
        self, db: AsyncSessionType, user_id: str
    ) -> list[str]:
        three_days_ago = date.today() - timedelta(days=2)
        start = datetime(
            three_days_ago.year, three_days_ago.month, three_days_ago.day, tzinfo=timezone.utc
        )
        result = await db.execute(
            select(FoodRecord.recorded_at)
            .where(
                FoodRecord.user_id == user_id,
                FoodRecord.recorded_at >= start,
            )
            .order_by(FoodRecord.recorded_at.desc())
        )
        dates: set[str] = set()
        for row in result.scalars().all():
            if hasattr(row, "date"):
                dates.add(row.date().isoformat())
            else:
                dates.add(str(row)[:10])
        return sorted(dates, reverse=True)

    async def chat(
        self,
        user: User,
        question: str,
        db: AsyncSessionType,
    ) -> dict[str, Any]:
        """Process a chat question and return the AI response."""
        if not self.llm.is_configured:
            return {
                "answer": "小谷暂时无法回答，请稍后再试",
                "related_to_today": False,
                "disclaimer": None,
                "ai_unavailable": True,
            }

        user_id = str(user.id)
        today_records = await self.get_today_records(db, user_id)
        recent_dates = await self.get_recent_dates(db, user_id)

        context = build_chat_context(user, question, today_records, recent_dates)
        prompt = build_chat_prompt(context)

        try:
            result = await self.llm.generate_json("ai_chat", prompt)
        except Exception as e:
            logger.warning(f"AI chat failed: {e}")
            return {
                "answer": "小谷暂时无法回答，请稍后再试",
                "related_to_today": False,
                "disclaimer": None,
                "ai_unavailable": True,
            }

        ai_log = result.pop("_log", None)
        return {
            "answer": str(result.get("answer", "")),
            "related_to_today": bool(result.get("related_to_today", False)),
            "disclaimer": result.get("disclaimer"),
            "ai_log": ai_log,
        }
