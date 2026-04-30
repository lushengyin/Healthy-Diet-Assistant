from fastapi import APIRouter

from app.core.deps import CurrentSubscription, CurrentUser
from app.schemas.subscription import QuotaInfo, SubscriptionStatusResponse
from app.services.subscription import SubscriptionService

router = APIRouter(prefix="/subscription", tags=["subscription"])


@router.get("/status", response_model=SubscriptionStatusResponse)
async def get_subscription_status(
    current_user: CurrentUser,
    current_subscription: CurrentSubscription,
) -> SubscriptionStatusResponse:
    food_used, food_limit, food_remaining = await SubscriptionService.get_quota(
        str(current_user.id), "food_record", current_subscription.plan
    )
    chat_used, chat_limit, chat_remaining = await SubscriptionService.get_quota(
        str(current_user.id), "chat", current_subscription.plan
    )

    return SubscriptionStatusResponse(
        id=current_subscription.id,
        user_id=current_subscription.user_id,
        plan=current_subscription.plan,
        status=current_subscription.status,
        started_at=current_subscription.started_at,
        expires_at=current_subscription.expires_at,
        quotas={
            "food_record": QuotaInfo(
                used=food_used, limit=food_limit, remaining=food_remaining
            ),
            "chat": QuotaInfo(
                used=chat_used, limit=chat_limit, remaining=chat_remaining
            ),
        },
    )
