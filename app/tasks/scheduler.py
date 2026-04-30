import logging
from datetime import date

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from app.db.base import async_session_factory
from app.db.redis import redis_client
from app.models.user import User
from app.services.daily_report import DailyReportLock, DailyReportService

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()
daily_report_service = DailyReportService()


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


def init_scheduler() -> None:
    scheduler.add_job(
        generate_daily_reports_for_active_users,
        "cron",
        hour=21,
        minute=0,
        id="daily_report_job",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Scheduler initialized with daily report job at 21:00")


def shutdown_scheduler() -> None:
    scheduler.shutdown(wait=False)
    logger.info("Scheduler shutdown")
