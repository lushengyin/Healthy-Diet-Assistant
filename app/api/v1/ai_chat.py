from fastapi import APIRouter, HTTPException

from app.core.deps import CurrentSubscription, CurrentUser, DBSession
from app.models.ai_call_log import AiCallLog
from app.schemas.ai_chat import ChatRequest, ChatResponse
from app.services.ai_chat import AIChatService
from app.services.subscription import SubscriptionService

router = APIRouter(prefix="/ai", tags=["ai-chat"])

ai_chat_service = AIChatService()


@router.post("/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    current_user: CurrentUser,
    current_subscription: CurrentSubscription,
    db: DBSession,
) -> ChatResponse:
    # Enforce chat quota
    allowed, used, limit, remaining = await SubscriptionService.check_and_increment(
        str(current_user.id), "chat", current_subscription.plan
    )
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Daily chat limit reached ({used}/{limit}). Upgrade to Pro for more chats.",
        )

    result = await ai_chat_service.chat(current_user, body.question, db)

    # Log the AI call if it was attempted
    ai_log = result.get("ai_log")
    if isinstance(ai_log, dict):
        log_entry = AiCallLog(
            user_id=current_user.id,
            scene=ai_log.get("scene", "ai_chat"),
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

    return ChatResponse(
        answer=result["answer"],
        related_to_today=bool(result.get("related_to_today", False)),
        disclaimer=result.get("disclaimer"),
    )
