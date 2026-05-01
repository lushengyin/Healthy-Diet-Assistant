import uuid
from typing import Any

from fastapi import APIRouter
from sqlalchemy import select

from app.core.deps import CurrentUser, DBSession
from app.models.user import User, UserProfile
from app.schemas.notification import (
    NotificationSettingsResponse,
    NotificationSettingsUpdateRequest,
)
from app.schemas.user import ProfileUpdateRequest, UserWithProfileResponse
from app.services.notification import NotificationService

router = APIRouter(tags=["users"])
notification_service = NotificationService()


def _user_with_profile(user: User) -> dict[str, Any]:
    result = {
        "id": user.id,
        "wx_openid": user.wx_openid,
        "wx_unionid": user.wx_unionid,
        "nickname": user.nickname,
        "avatar_url": user.avatar_url,
        "status": user.status,
        "created_at": user.created_at,
        "updated_at": user.updated_at,
    }
    if user.profile:
        result["profile"] = {
            "gender": user.profile.gender,
            "age": user.profile.age,
            "height_cm": user.profile.height_cm,
            "weight_kg": user.profile.weight_kg,
            "goal": user.profile.goal,
            "activity_level": user.profile.activity_level,
            "allergies": user.profile.allergies,
            "preferences": user.profile.preferences,
        }
    else:
        result["profile"] = None
    return result


@router.get("/me", response_model=UserWithProfileResponse)
async def get_me(current_user: CurrentUser) -> UserWithProfileResponse:
    return UserWithProfileResponse(**_user_with_profile(current_user))


@router.put("/me/profile", response_model=UserWithProfileResponse)
async def update_profile(
    body: ProfileUpdateRequest,
    current_user: CurrentUser,
    db: DBSession,
) -> UserWithProfileResponse:
    # Refresh user with profile loaded
    result = await db.execute(
        select(User).where(User.id == current_user.id)
    )
    user = result.scalar_one()

    if user.profile is None:
        user.profile = UserProfile(
            id=uuid.uuid4(),
            user_id=user.id,
        )
        db.add(user.profile)

    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(user.profile, field, value)

    await db.flush()
    await db.refresh(user)
    return UserWithProfileResponse(**_user_with_profile(user))


@router.get("/me/notification-settings", response_model=NotificationSettingsResponse)
async def get_notification_settings(
    current_user: CurrentUser,
    db: DBSession,
) -> NotificationSettingsResponse:
    settings = await notification_service.get_or_create_settings(db, current_user.id)
    await db.commit()
    return NotificationSettingsResponse.model_validate(settings)


@router.put("/me/notification-settings", response_model=NotificationSettingsResponse)
async def update_notification_settings(
    body: NotificationSettingsUpdateRequest,
    current_user: CurrentUser,
    db: DBSession,
) -> NotificationSettingsResponse:
    updates = body.model_dump(exclude_unset=True)
    settings = await notification_service.update_settings(db, current_user.id, updates)
    await db.commit()
    return NotificationSettingsResponse.model_validate(settings)
