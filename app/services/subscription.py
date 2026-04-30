import logging
from datetime import date, datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession as AsyncSessionType

from app.db.redis import get_redis
from app.models.subscription import Subscription

logger = logging.getLogger(__name__)

FREE_LIMITS: dict[str, int] = {
    "food_record": 3,
    "chat": 1,
    "history_days": 3,
}

PRO_LIMITS: dict[str, int] = {
    "food_record": 999999,
    "chat": 20,
    "history_days": 999999,
}


def _quota_key(resource: str, user_id: str) -> str:
    today = date.today().strftime("%Y%m%d")
    return f"quota:{resource}:{user_id}:{today}"


def _get_limit(plan: str, resource: str) -> int:
    limits = PRO_LIMITS if plan == "pro" else FREE_LIMITS
    return limits.get(resource, 0)


class SubscriptionService:
    """Manages subscriptions, quotas, and permission checks."""

    @staticmethod
    async def get_subscription(db: AsyncSessionType, user_id: str) -> Subscription | None:
        result = await db.execute(
            select(Subscription).where(Subscription.user_id == user_id)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def ensure_free_subscription(db: AsyncSessionType, user_id: str) -> Subscription:
        """Create default free subscription if user doesn't have one."""
        sub = await SubscriptionService.get_subscription(db, user_id)
        if sub is None:
            import uuid

            sub = Subscription(
                user_id=uuid.UUID(user_id),
                plan="free",
                status="active",
            )
            db.add(sub)
            await db.flush()
            await db.refresh(sub)
        return sub

    @staticmethod
    async def get_quota(
        user_id: str, resource: str, plan: str
    ) -> tuple[int, int, int]:
        """Get (used, limit, remaining) for a resource."""
        try:
            redis = await get_redis()
            key = _quota_key(resource, user_id)
            used = int(await redis.get(key) or 0)
            limit = _get_limit(plan, resource)
            remaining = max(0, limit - used)
            return used, limit, remaining
        except Exception:
            return 0, 999999, 999999

    @staticmethod
    async def check_and_increment(
        user_id: str, resource: str, plan: str
    ) -> tuple[bool, int, int, int]:
        """Check quota and increment. Returns (allowed, used_before_inc, limit, remaining)."""
        try:
            redis = await get_redis()
            key = _quota_key(resource, user_id)
            limit = _get_limit(plan, resource)

            used_str = await redis.get(key)
            used = int(used_str) if used_str else 0

            if used >= limit:
                return False, used, limit, max(0, limit - used)

            new_used = await redis.incr(key)
            if new_used == 1:
                now = datetime.now(timezone.utc)
                tomorrow = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
                ttl = int((tomorrow - now).total_seconds())
                await redis.expire(key, ttl)

            remaining = max(0, limit - new_used)
            return True, new_used, limit, remaining
        except Exception:
            return True, 0, 999999, 999999

    @staticmethod
    def get_history_start_date(plan: str) -> date | None:
        """Get the earliest date for history queries. None means unlimited."""
        if plan == "pro":
            return None
        days = FREE_LIMITS["history_days"]
        return date.today() - timedelta(days=days - 1)
