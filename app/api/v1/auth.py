import uuid

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.core.deps import DBSession
from app.core.security import create_access_token
from app.models.user import User
from app.schemas.user import TokenResponse, WeChatLoginRequest
from app.services.subscription import SubscriptionService
from app.services.wechat import exchange_code_for_openid

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/wechat-login", response_model=TokenResponse)
async def wechat_login(body: WeChatLoginRequest, db: DBSession) -> TokenResponse:
    try:
        wx_data = await exchange_code_for_openid(body.code)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid WeChat code")
    except Exception:
        raise HTTPException(status_code=502, detail="WeChat API unavailable")

    openid = wx_data["openid"]
    unionid = wx_data.get("unionid")

    result = await db.execute(select(User).where(User.wx_openid == openid))
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            id=uuid.uuid4(),
            wx_openid=openid,
            wx_unionid=unionid,
        )
        db.add(user)
        await db.flush()
        # Assign free subscription to new user
        await SubscriptionService.ensure_free_subscription(db, str(user.id))

    token = create_access_token(str(user.id))
    return TokenResponse(access_token=token)
