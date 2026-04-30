import logging
from typing import Any

from fastapi import APIRouter, HTTPException, status

from app.core.deps import CurrentSubscription, CurrentUser, DBSession
from app.db.redis import get_redis
from app.schemas.diagnosis import ThreeDayDiagnosisResponse
from app.services.diagnosis import DiagnosisLock, ThreeDayDiagnosisService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reports/diagnosis", tags=["diagnosis"])

diagnosis_service = ThreeDayDiagnosisService()

FREE_PREVIEW_MESSAGE = "开通 Pro 查看完整3天饮食趋势分析和个性化改善建议"


def _gate_diagnosis_for_plan(
    result: dict[str, Any], plan: str
) -> ThreeDayDiagnosisResponse:
    if not result.get("has_data"):
        return ThreeDayDiagnosisResponse(has_data=False)

    if plan == "pro":
        return ThreeDayDiagnosisResponse(
            has_data=True,
            three_day_score=result.get("three_day_score"),
            trends=result.get("trends", []),
            good_signs=result.get("good_signs", []),
            warning_signs=result.get("warning_signs", []),
            core_insight=result.get("core_insight", ""),
            actionable_suggestions=result.get("actionable_suggestions", []),
        )

    # Free tier: preview only
    core_insight = result.get("core_insight", "")
    preview_insight = ""
    if core_insight:
        sentences = core_insight.split("。")
        preview_insight = sentences[0] + "。" if sentences else ""

    return ThreeDayDiagnosisResponse(
        has_data=True,
        three_day_score=result.get("three_day_score"),
        trends=[],
        good_signs=[],
        warning_signs=[],
        core_insight=preview_insight,
        actionable_suggestions=[],
        upgrade_prompt=FREE_PREVIEW_MESSAGE,
    )


@router.get("/three-days", response_model=ThreeDayDiagnosisResponse)
async def get_three_day_diagnosis(
    current_user: CurrentUser,
    current_subscription: CurrentSubscription,
    db: DBSession,
) -> ThreeDayDiagnosisResponse:
    redis = await get_redis()
    lock = DiagnosisLock(redis)

    acquired = await lock.acquire(str(current_user.id))
    if not acquired:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Diagnosis generation already in progress",
        )

    try:
        result = await diagnosis_service.generate_diagnosis(current_user, db)
        await db.commit()

        if not result.get("has_data"):
            return ThreeDayDiagnosisResponse(has_data=False)

        return _gate_diagnosis_for_plan(result, current_subscription.plan)
    finally:
        await lock.release(str(current_user.id))
