import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select, func as sa_func

from app.core.deps import CurrentUser, DBSession
from app.models.food_record import FoodRecord
from app.schemas.food_record import (
    FoodRecordCreate,
    FoodRecordListResponse,
    FoodRecordResponse,
    FoodRecordsByMealType,
    FoodRecordUpdate,
)

router = APIRouter(prefix="/food-records", tags=["food-records"])


def _record_to_response(record: FoodRecord) -> FoodRecordResponse:
    return FoodRecordResponse.model_validate(record)


@router.post("", response_model=FoodRecordResponse, status_code=status.HTTP_201_CREATED)
async def create_food_record(
    body: FoodRecordCreate,
    current_user: CurrentUser,
    db: DBSession,
) -> FoodRecordResponse:
    record = FoodRecord(
        user_id=current_user.id,
        meal_type=body.meal_type,
        raw_text=body.raw_text,
        recorded_at=body.recorded_at or datetime.now(timezone.utc),
    )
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
    db: DBSession,
    start_date: date | None = Query(None, description="Start date (inclusive)"),
    end_date: date | None = Query(None, description="End date (inclusive)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> FoodRecordListResponse:
    conditions = [FoodRecord.user_id == current_user.id]

    if start_date:
        conditions.append(
            FoodRecord.recorded_at >= datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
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
