import logging
from datetime import date

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app.core.deps import CurrentSubscription, CurrentUser, DBSession
from app.db.redis import get_redis
from app.models.daily_report import DailyReport
from app.schemas.daily_report import DailyReportGenerateResponse, DailyReportResponse
from app.services.daily_report import DailyReportLock, DailyReportService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reports/daily", tags=["daily-report"])

daily_report_service = DailyReportService()


def _gate_report_for_plan(
    report: DailyReport, plan: str
) -> DailyReportResponse:
    highlights = report.highlights
    concerns = report.concerns
    suggestions = report.suggestions

    if plan != "pro":
        highlights = []
        concerns = []
        suggestions = []

    return DailyReportResponse(
        id=report.id,
        user_id=report.user_id,
        report_date=report.report_date,
        score=report.score,
        summary=report.summary,
        nutrition=report.nutrition,
        highlights=highlights,
        concerns=concerns,
        suggestions=suggestions,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


@router.post("/generate", response_model=DailyReportGenerateResponse)
async def generate_daily_report(
    current_user: CurrentUser,
    current_subscription: CurrentSubscription,
    db: DBSession,
    target_date: date = Query(None, description="Target date (default: today)"),
) -> DailyReportGenerateResponse:
    report_date = target_date or date.today()

    redis = await get_redis()
    lock = DailyReportLock(redis)

    acquired = await lock.acquire(str(current_user.id), report_date)
    if not acquired:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Report generation already in progress",
        )

    try:
        result = await daily_report_service.generate_report(current_user, db, report_date)

        if not result.get("generated"):
            reason = result.get("reason", "Unknown error")
            if reason == "No food records for today":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="No food records for this date, cannot generate report",
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to generate report: {reason}",
            )

        report = result["report"]
        await db.commit()

        gated = _gate_report_for_plan(report, current_subscription.plan)

        return DailyReportGenerateResponse(
            id=gated.id,
            user_id=gated.user_id,
            report_date=gated.report_date,
            score=gated.score,
            summary=gated.summary,
            nutrition=gated.nutrition,
            highlights=gated.highlights,
            concerns=gated.concerns,
            suggestions=gated.suggestions,
            created_at=gated.created_at,
            updated_at=gated.updated_at,
        )
    finally:
        await lock.release(str(current_user.id), report_date)


@router.get("", response_model=DailyReportResponse | None)
async def get_daily_report(
    current_user: CurrentUser,
    current_subscription: CurrentSubscription,
    db: DBSession,
    target_date: date = Query(..., alias="date", description="Report date (YYYY-MM-DD)"),
) -> DailyReportResponse | None:
    result = await db.execute(
        select(DailyReport).where(
            DailyReport.user_id == current_user.id,
            DailyReport.report_date == target_date,
        )
    )
    report = result.scalar_one_or_none()

    if report is None:
        return None

    return _gate_report_for_plan(report, current_subscription.plan)
