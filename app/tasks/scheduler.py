import logging
from datetime import date, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from app.db.base import async_session_factory
from app.db.redis import redis_client
from app.models.user import User
from app.services.daily_report import DailyReportLock, DailyReportService
from app.services.weekly_report import WeeklyReportLock, WeeklyReportService

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()
daily_report_service = DailyReportService()
weekly_report_service = WeeklyReportService()


async def generate_daily_reports_for_active_users() -> None:
    """Scheduled job: generate daily reports for all active users at 21:00."""
    today = date.today()
    logger.info(f"Starting daily report generation for {today}")

    async with async_session_factory() as db:
        result = await db.execute(
            select(User).where(User.status == "active")
        )
        users = result.scalars().all()

        generated = 0
        skipped = 0

        for user in users:
            lock = DailyReportLock(redis_client)
            acquired = await lock.acquire(str(user.id), today)
            if not acquired:
                skipped += 1
                continue

            try:
                report_result = await daily_report_service.generate_report(user, db, today)
                if report_result.get("generated"):
                    generated += 1
            except Exception as e:
                logger.error(f"Failed to generate report for user {user.id}: {e}")
            finally:
                await lock.release(str(user.id), today)

        await db.commit()

    logger.info(f"Daily report generation complete: {generated} generated, {skipped} skipped")


async def generate_weekly_reports_for_pro_users() -> None:
    """Scheduled job: generate weekly reports for Pro users every Sunday at 20:00."""
    today = date.today()
    week_start = today - timedelta(days=today.weekday())  # Monday of current week
    logger.info(f"Starting weekly report generation for week {week_start}")

    async with async_session_factory() as db:
        result = await db.execute(
            select(User).where(User.status == "active")
        )
        users = result.scalars().all()

        generated = 0
        skipped = 0

        from app.models.subscription import Subscription

        for user in users:
            # Check if user has a Pro subscription
            sub_result = await db.execute(
                select(Subscription).where(
                    Subscription.user_id == user.id,
                    Subscription.status == "active",
                )
            )
            subscription = sub_result.scalar_one_or_none()

            if not subscription or subscription.plan != "pro":
                skipped += 1
                continue

            lock = WeeklyReportLock(redis_client)
            acquired = await lock.acquire(str(user.id), week_start)
            if not acquired:
                skipped += 1
                continue

            try:
                report_result = await weekly_report_service.generate_report(user, db)
                if report_result.get("generated"):
                    generated += 1
            except Exception as e:
                logger.error(f"Failed to generate weekly report for user {user.id}: {e}")
            finally:
                await lock.release(str(user.id), week_start)

        await db.commit()

    logger.info(f"Weekly report generation complete: {generated} generated, {skipped} skipped")


def init_scheduler() -> None:
    scheduler.add_job(
        generate_daily_reports_for_active_users,
        "cron",
        hour=21,
        minute=0,
        id="daily_report_job",
        replace_existing=True,
    )
    scheduler.add_job(
        generate_weekly_reports_for_pro_users,
        "cron",
        day_of_week="sun",
        hour=20,
        minute=0,
        id="weekly_report_job",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Scheduler initialized with daily report job at 21:00 and weekly report job on Sunday at 20:00")


def shutdown_scheduler() -> None:
    scheduler.shutdown(wait=False)
    logger.info("Scheduler shutdown")
