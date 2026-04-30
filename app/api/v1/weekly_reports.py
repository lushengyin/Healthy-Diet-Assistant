import logging
import uuid
from datetime import date, datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app.core.deps import CurrentSubscription, CurrentUser, DBSession
from app.db.redis import get_redis
from app.models.weekly_report import WeeklyReport
from app.schemas.weekly_report import WeeklyReportResponse
from app.services.weekly_report import _get_monday_of_week, WeeklyReportLock, WeeklyReportService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reports/weekly", tags=["weekly-report"])

weekly_report_service = WeeklyReportService()

FREE_WEEKLY_MESSAGE = "开通 Pro 解锁完整周报，查看饮食趋势分析和改善建议"


def _make_empty_response() -> WeeklyReportResponse:
    placeholder_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    return WeeklyReportResponse(
        id=placeholder_id,
        user_id=placeholder_id,
        week_start=date.today(),
        week_end=date.today(),
        content=None,
        markdown=None,
        is_pro_only=True,
        has_data=False,
        upgrade_prompt=None,
        created_at=now,
        updated_at=now,
    )


def _gate_weekly_report_for_plan(
    report: WeeklyReport, plan: str
) -> WeeklyReportResponse:
    if plan == "pro":
        return WeeklyReportResponse(
            id=report.id,
            user_id=report.user_id,
            week_start=report.week_start,
            week_end=report.week_end,
            score=report.score,
            content=report.content,
            markdown=report.markdown,
            is_pro_only=report.is_pro_only,
            has_data=True,
            created_at=report.created_at,
            updated_at=report.updated_at,
        )

    # Free tier: locked preview
    content = report.content or {}
    preview_content: dict[str, Any] = {
        "weekly_score": content.get("weekly_score"),
        "weekly_score_change": 0,
        "core_insight": "",
    }
    if content.get("core_insight"):
        sentences = str(content["core_insight"]).split("。")
        preview_content["core_insight"] = sentences[0] + "。" if sentences else ""

    return WeeklyReportResponse(
        id=report.id,
        user_id=report.user_id,
        week_start=report.week_start,
        week_end=report.week_end,
        score=report.score,
        content=preview_content,
        markdown=None,
        is_pro_only=True,
        has_data=True,
        upgrade_prompt=FREE_WEEKLY_MESSAGE,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


@router.get("/current", response_model=WeeklyReportResponse)
async def get_current_weekly_report(
    current_user: CurrentUser,
    current_subscription: CurrentSubscription,
    db: DBSession,
) -> WeeklyReportResponse:
    today = date.today()
    week_start = _get_monday_of_week(today)

    result = await db.execute(
        select(WeeklyReport).where(
            WeeklyReport.user_id == current_user.id,
            WeeklyReport.week_start == week_start,
        )
    )
    report = result.scalar_one_or_none()

    if report is None:
        return _make_empty_response()

    return _gate_weekly_report_for_plan(report, current_subscription.plan)


@router.get("", response_model=WeeklyReportResponse)
async def get_weekly_report(
    current_user: CurrentUser,
    current_subscription: CurrentSubscription,
    db: DBSession,
    week_start: date = Query(..., description="Week start date (Monday, YYYY-MM-DD)"),
) -> WeeklyReportResponse:
    result = await db.execute(
        select(WeeklyReport).where(
            WeeklyReport.user_id == current_user.id,
            WeeklyReport.week_start == week_start,
        )
    )
    report = result.scalar_one_or_none()

    if report is None:
        return _make_empty_response()

    return _gate_weekly_report_for_plan(report, current_subscription.plan)


@router.post("/generate", response_model=WeeklyReportResponse)
async def generate_weekly_report(
    current_user: CurrentUser,
    current_subscription: CurrentSubscription,
    db: DBSession,
) -> WeeklyReportResponse:
    if current_subscription.plan != "pro":
        raise HTTPException(
            status_code=40301,
            detail="Pro subscription required to generate weekly reports",
        )

    today = date.today()
    week_start = _get_monday_of_week(today)

    redis = await get_redis()
    lock = WeeklyReportLock(redis)

    acquired = await lock.acquire(str(current_user.id), week_start)
    if not acquired:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Weekly report generation already in progress",
        )

    try:
        result = await weekly_report_service.generate_report(current_user, db)

        if not result.get("generated"):
            reason = result.get("reason", "Unknown error")
            if reason == "No food records for this week":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="No food records for this week, cannot generate report",
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to generate report: {reason}",
            )

        report = result["report"]
        await db.commit()

        return _gate_weekly_report_for_plan(report, current_subscription.plan)
    finally:
        await lock.release(str(current_user.id), week_start)
