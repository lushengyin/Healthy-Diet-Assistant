import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select, func as sa_func

from app.ai.food_parser import FoodParserService
from app.core.deps import CurrentSubscription, CurrentUser, DBSession
from app.models.ai_call_log import AiCallLog
from app.models.food_record import FoodRecord
from app.schemas.food_record import (
    FoodRecordCreate,
    FoodRecordFeedback,
    FoodRecordListResponse,
    FoodRecordResponse,
    FoodRecordsByMealType,
    FoodRecordUpdate,
)
from app.services.subscription import SubscriptionService

router = APIRouter(prefix="/food-records", tags=["food-records"])

food_parser = FoodParserService()


def _record_to_response(record: FoodRecord) -> FoodRecordResponse:
    feedback = None
    nutrition = record.nutrition
    if isinstance(nutrition, dict) and "feedback" in nutrition:
        fb = nutrition["feedback"]
        if isinstance(fb, dict):
            feedback = FoodRecordFeedback(
                summary=str(fb.get("summary", "")),
                suggestion=str(fb.get("suggestion", "")),
            )
    return FoodRecordResponse(
        id=record.id,
        user_id=record.user_id,
        meal_type=record.meal_type,
        raw_text=record.raw_text,
        parsed_foods=record.parsed_foods,
        nutrition=record.nutrition,
        calories_est=record.calories_est,
        protein_est=record.protein_est,
        carbs_est=record.carbs_est,
        fat_est=record.fat_est,
        fiber_est=record.fiber_est,
        health_score=record.health_score,
        ai_confidence=record.ai_confidence,
        feedback=feedback,
        recorded_at=record.recorded_at,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


@router.post("", response_model=FoodRecordResponse, status_code=status.HTTP_201_CREATED)
async def create_food_record(
    body: FoodRecordCreate,
    current_user: CurrentUser,
    current_subscription: CurrentSubscription,
    db: DBSession,
) -> FoodRecordResponse:
    # Enforce quota for free users
    allowed, used, limit, remaining = await SubscriptionService.check_and_increment(
        str(current_user.id), "food_record", current_subscription.plan
    )
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Daily food record limit reached ({used}/{limit}). Upgrade to Pro for unlimited records.",
        )

    record = FoodRecord(
        user_id=current_user.id,
        meal_type=body.meal_type,
        raw_text=body.raw_text,
        recorded_at=body.recorded_at or datetime.now(timezone.utc),
    )

    # Attempt AI parsing
    parsed = await food_parser.parse(body.raw_text, body.meal_type)
    if parsed["ai_success"]:
        record.parsed_foods = parsed["parsed_foods"]
        record.nutrition = parsed["nutrition"]
        record.calories_est = parsed["calories_est"]
        record.protein_est = parsed["protein_est"]
        record.carbs_est = parsed["carbs_est"]
        record.fat_est = parsed["fat_est"]
        record.fiber_est = parsed["fiber_est"]
        record.ai_confidence = parsed["ai_confidence"]

    # Log the AI call if it was attempted
    ai_log = parsed.get("ai_log")
    if isinstance(ai_log, dict):
        log_entry = AiCallLog(
            user_id=current_user.id,
            scene=ai_log.get("scene", "food_parser"),
            model_name=ai_log.get("model_name", ""),
            prompt_tokens=ai_log.get("prompt_tokens"),
            completion_tokens=ai_log.get("completion_tokens"),
            latency_ms=ai_log.get("latency_ms"),
            request_payload=ai_log.get("request_payload"),
            response_payload=ai_log.get("response_payload"),
            success=bool(ai_log.get("success", False)),
            error_message=ai_log.get("error_message"),
        )
        db.add(log_entry)

    db.add(record)
    await db.flush()
    await db.refresh(record)
    return _record_to_response(record)


@router.get("/today", response_model=FoodRecordsByMealType)
async def get_today_records(
    current_user: CurrentUser,
    db: DBSession,
) -> FoodRecordsByMealType:
    today = date.today()
    start_of_day = datetime(today.year, today.month, today.day, tzinfo=timezone.utc)
    end_of_day = datetime(
        today.year, today.month, today.day, 23, 59, 59, 999999, tzinfo=timezone.utc
    )

    result = await db.execute(
        select(FoodRecord)
        .where(
            FoodRecord.user_id == current_user.id,
            FoodRecord.recorded_at >= start_of_day,
            FoodRecord.recorded_at <= end_of_day,
        )
        .order_by(FoodRecord.recorded_at.desc())
    )
    records = result.scalars().all()

    grouped: dict[str, list[FoodRecordResponse]] = {
        "breakfast": [],
        "lunch": [],
        "dinner": [],
        "snack": [],
    }
    for record in records:
        grouped.setdefault(record.meal_type, []).append(_record_to_response(record))

    return FoodRecordsByMealType.model_validate(grouped)


@router.get("", response_model=FoodRecordListResponse)
async def list_food_records(
    current_user: CurrentUser,
    current_subscription: CurrentSubscription,
    db: DBSession,
    start_date: date | None = Query(None, description="Start date (inclusive)"),
    end_date: date | None = Query(None, description="End date (inclusive)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> FoodRecordListResponse:
    conditions = [FoodRecord.user_id == current_user.id]

    # Enforce history window for free users
    min_start = SubscriptionService.get_history_start_date(current_subscription.plan)
    if min_start:
        if start_date and start_date < min_start:
            raise HTTPException(
                status_code=429,
                detail="Free tier only supports the last 3 days of history. Upgrade to Pro for unlimited history.",
            )
        if not start_date:
            start_date = min_start

    if start_date:
        conditions.append(
            FoodRecord.recorded_at
            >= datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
        )
    if end_date:
        conditions.append(
            FoodRecord.recorded_at
            <= datetime.combine(end_date, datetime.max.time(), tzinfo=timezone.utc)
        )

    count_q = select(sa_func.count()).select_from(FoodRecord).where(*conditions)
    total = (await db.execute(count_q)).scalar_one()

    q = (
        select(FoodRecord)
        .where(*conditions)
        .order_by(FoodRecord.recorded_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    records = (await db.execute(q)).scalars().all()

    return FoodRecordListResponse(
        items=[_record_to_response(r) for r in records],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{record_id}", response_model=FoodRecordResponse)
async def get_food_record(
    record_id: uuid.UUID,
    current_user: CurrentUser,
    db: DBSession,
) -> FoodRecordResponse:
    result = await db.execute(
        select(FoodRecord).where(
            FoodRecord.id == record_id,
            FoodRecord.user_id == current_user.id,
        )
    )
    record = result.scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")
    return _record_to_response(record)


@router.put("/{record_id}", response_model=FoodRecordResponse)
async def update_food_record(
    record_id: uuid.UUID,
    body: FoodRecordUpdate,
    current_user: CurrentUser,
    db: DBSession,
) -> FoodRecordResponse:
    result = await db.execute(
        select(FoodRecord).where(
            FoodRecord.id == record_id,
            FoodRecord.user_id == current_user.id,
        )
    )
    record = result.scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")

    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(record, field, value)

    await db.flush()
    await db.refresh(record)
    return _record_to_response(record)


@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_food_record(
    record_id: uuid.UUID,
    current_user: CurrentUser,
    db: DBSession,
) -> None:
    result = await db.execute(
        select(FoodRecord).where(
            FoodRecord.id == record_id,
            FoodRecord.user_id == current_user.id,
        )
    )
    record = result.scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")

    await db.delete(record)
    await db.flush()
