import logging
from datetime import date, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from app.db.base import async_session_factory
from app.db.redis import redis_client
from app.models.user import User
from app.services.daily_report import DailyReportLock, DailyReportService
from app.services.notification import NotificationService
from app.services.weekly_report import WeeklyReportLock, WeeklyReportService

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()
daily_report_service = DailyReportService()
weekly_report_service = WeeklyReportService()
notification_service = NotificationService()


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


async def send_record_reminders(meal_type: str) -> None:
    """Scheduled job: remind active users to record lunch or dinner."""
    logger.info("Starting %s record reminders", meal_type)

    async with async_session_factory() as db:
        result = await db.execute(select(User).where(User.status == "active"))
        users = result.scalars().all()

        sent = 0
        for user in users:
            try:
                did_send = await notification_service.send_record_reminder_if_needed(
                    db, user, meal_type
                )
                if did_send:
                    sent += 1
            except Exception as e:
                logger.error("Failed record reminder for user %s: %s", user.id, e)

        await db.commit()

    logger.info("%s record reminders complete: %s sent", meal_type, sent)


async def send_daily_report_ready_notifications() -> None:
    """Scheduled job: notify active users that daily reports are ready."""
    logger.info("Starting daily report ready notifications")

    async with async_session_factory() as db:
        result = await db.execute(select(User).where(User.status == "active"))
        users = result.scalars().all()

        sent = 0
        for user in users:
            try:
                did_send = await notification_service.send_daily_report_ready(db, user)
                if did_send:
                    sent += 1
            except Exception as e:
                logger.error("Failed daily report notification for user %s: %s", user.id, e)

        await db.commit()

    logger.info("Daily report ready notifications complete: %s sent", sent)


async def send_weekly_report_ready_notifications() -> None:
    """Scheduled job: notify active users that weekly reports are ready."""
    logger.info("Starting weekly report ready notifications")

    async with async_session_factory() as db:
        result = await db.execute(select(User).where(User.status == "active"))
        users = result.scalars().all()

        sent = 0
        for user in users:
            try:
                did_send = await notification_service.send_weekly_report_ready(db, user)
                if did_send:
                    sent += 1
            except Exception as e:
                logger.error("Failed weekly report notification for user %s: %s", user.id, e)

        await db.commit()

    logger.info("Weekly report ready notifications complete: %s sent", sent)


def init_scheduler() -> None:
    scheduler.add_job(
        send_record_reminders,
        "cron",
        hour=12,
        minute=0,
        args=["lunch"],
        id="record_reminder_lunch_job",
        replace_existing=True,
    )
    scheduler.add_job(
        send_record_reminders,
        "cron",
        hour=18,
        minute=0,
        args=["dinner"],
        id="record_reminder_dinner_job",
        replace_existing=True,
    )
    scheduler.add_job(
        generate_daily_reports_for_active_users,
        "cron",
        hour=21,
        minute=0,
        id="daily_report_job",
        replace_existing=True,
    )
    scheduler.add_job(
        send_daily_report_ready_notifications,
        "cron",
        hour=21,
        minute=5,
        id="daily_report_ready_job",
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
    scheduler.add_job(
        send_weekly_report_ready_notifications,
        "cron",
        day_of_week="sun",
        hour=20,
        minute=5,
        id="weekly_report_ready_job",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Scheduler initialized with reports and notification reminder jobs")


def shutdown_scheduler() -> None:
    scheduler.shutdown(wait=False)
    logger.info("Scheduler shutdown")
