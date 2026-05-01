import logging
import uuid
from datetime import date, datetime, time, timezone
from typing import Any

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.food_record import FoodRecord
from app.models.notification import NotificationLog, NotificationSetting
from app.models.user import User
from app.services.wechat import get_access_token

logger = logging.getLogger(__name__)

MAX_NOTIFICATIONS_PER_DAY = 2


class WeChatSubscribeMessageService:
    """Thin wrapper around WeChat subscribe message API."""

    async def send(
        self,
        *,
        openid: str,
        template_id: str,
        page: str,
        data: dict[str, Any],
    ) -> None:
        if not template_id:
            raise ValueError("WeChat subscribe template id is not configured")

        access_token = await get_access_token()
        url = (
            "https://api.weixin.qq.com/cgi-bin/message/subscribe/send"
            f"?access_token={access_token}"
        )
        payload = {
            "touser": openid,
            "template_id": template_id,
            "page": page,
            "data": data,
        }

        async with AsyncClient(timeout=10) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            result = resp.json()
            if result.get("errcode", 0) != 0:
                raise ValueError(result.get("errmsg", "WeChat subscribe message failed"))


class NotificationService:
    def __init__(
        self,
        sender: WeChatSubscribeMessageService | None = None,
    ) -> None:
        self.sender = sender or WeChatSubscribeMessageService()

    async def get_or_create_settings(
        self, db: AsyncSession, user_id: uuid.UUID
    ) -> NotificationSetting:
        result = await db.execute(
            select(NotificationSetting).where(NotificationSetting.user_id == user_id)
        )
        setting = result.scalar_one_or_none()
        if setting is None:
            setting = NotificationSetting(user_id=user_id)
            db.add(setting)
            await db.flush()
            await db.refresh(setting)
        return setting

    async def update_settings(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        updates: dict[str, bool],
    ) -> NotificationSetting:
        setting = await self.get_or_create_settings(db, user_id)
        for field, value in updates.items():
            setattr(setting, field, value)
        await db.flush()
        await db.refresh(setting)
        return setting

    async def notifications_sent_today(self, db: AsyncSession, user_id: uuid.UUID) -> int:
        start = datetime.combine(date.today(), time.min, tzinfo=timezone.utc)
        result = await db.execute(
            select(func.count(NotificationLog.id)).where(
                NotificationLog.user_id == user_id,
                NotificationLog.created_at >= start,
                NotificationLog.send_status == "sent",
            )
        )
        return int(result.scalar_one())

    async def create_log(
        self,
        db: AsyncSession,
        *,
        user_id: uuid.UUID,
        notification_type: str,
        title: str,
        content: str,
        status: str,
        error_message: str | None = None,
    ) -> NotificationLog:
        log = NotificationLog(
            user_id=user_id,
            channel="wechat",
            type=notification_type,
            title=title,
            content=content,
            send_status=status,
            error_message=error_message,
        )
        db.add(log)
        await db.flush()
        return log

    async def send_notification(
        self,
        db: AsyncSession,
        user: User,
        *,
        notification_type: str,
        title: str,
        content: str,
        template_id: str,
        page: str,
    ) -> bool:
        sent_today = await self.notifications_sent_today(db, user.id)
        if sent_today >= MAX_NOTIFICATIONS_PER_DAY:
            await self.create_log(
                db,
                user_id=user.id,
                notification_type=notification_type,
                title=title,
                content=content,
                status="skipped",
                error_message="Daily notification limit reached",
            )
            return False

        try:
            await self.sender.send(
                openid=user.wx_openid,
                template_id=template_id,
                page=page,
                data={
                    "thing1": {"value": title[:20]},
                    "thing2": {"value": content[:20]},
                },
            )
        except Exception as exc:
            logger.warning("Failed to send notification to %s: %s", user.id, exc)
            await self.create_log(
                db,
                user_id=user.id,
                notification_type=notification_type,
                title=title,
                content=content,
                status="failed",
                error_message=str(exc),
            )
            return False

        await self.create_log(
            db,
            user_id=user.id,
            notification_type=notification_type,
            title=title,
            content=content,
            status="sent",
        )
        return True

    async def has_meal_record(
        self, db: AsyncSession, user_id: uuid.UUID, meal_type: str
    ) -> bool:
        start = datetime.combine(date.today(), time.min, tzinfo=timezone.utc)
        end = datetime.combine(date.today(), time.max, tzinfo=timezone.utc)
        result = await db.execute(
            select(FoodRecord.id).where(
                FoodRecord.user_id == user_id,
                FoodRecord.meal_type == meal_type,
                FoodRecord.recorded_at >= start,
                FoodRecord.recorded_at <= end,
            ).limit(1)
        )
        return result.scalar_one_or_none() is not None

    async def send_record_reminder_if_needed(
        self, db: AsyncSession, user: User, meal_type: str
    ) -> bool:
        setting = await self.get_or_create_settings(db, user.id)
        if not setting.record_reminder_enabled:
            return False

        if await self.has_meal_record(db, user.id, meal_type):
            return False

        meal_name = "午餐" if meal_type == "lunch" else "晚餐"
        content = f"🍽️ {meal_name}吃了什么？说句话记录一下吧～"
        return await self.send_notification(
            db,
            user,
            notification_type="record_reminder",
            title=f"{meal_name}记录提醒",
            content=content,
            template_id=settings.WECHAT_SUBSCRIBE_RECORD_TEMPLATE_ID,
            page="pages/records/records",
        )

    async def send_daily_report_ready(self, db: AsyncSession, user: User) -> bool:
        setting = await self.get_or_create_settings(db, user.id)
        if not setting.daily_summary_enabled:
            return False

        return await self.send_notification(
            db,
            user,
            notification_type="daily_summary",
            title="今日饮食总结已生成",
            content="今天的饮食总结准备好了，来看看小谷的建议吧～",
            template_id=settings.WECHAT_SUBSCRIBE_DAILY_TEMPLATE_ID,
            page="pages/report/report",
        )

    async def send_weekly_report_ready(self, db: AsyncSession, user: User) -> bool:
        setting = await self.get_or_create_settings(db, user.id)
        if not setting.weekly_report_enabled:
            return False

        return await self.send_notification(
            db,
            user,
            notification_type="weekly_report",
            title="本周饮食报告已生成",
            content="这一周的饮食趋势和改善建议已经准备好了～",
            template_id=settings.WECHAT_SUBSCRIBE_WEEKLY_TEMPLATE_ID,
            page="pages/weekly-report/weekly-report",
        )
