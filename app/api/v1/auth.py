import uuid

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.core.config import settings
from app.core.deps import DBSession
from app.core.security import create_access_token
from app.models.user import User
from app.schemas.user import DevLoginRequest, TokenResponse, WeChatLoginRequest
from app.services.subscription import SubscriptionService
from app.services.wechat import exchange_code_for_openid

router = APIRouter(prefix="/auth", tags=["auth"])


async def _create_or_get_user(db: DBSession, openid: str, unionid: str | None = None) -> User:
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
        await SubscriptionService.ensure_free_subscription(db, str(user.id))

    return user


@router.post("/dev-login", response_model=TokenResponse)
async def dev_login(body: DevLoginRequest, db: DBSession) -> TokenResponse:
    """Dev-only login that bypasses WeChat. Requires DEBUG=true."""
    if not settings.DEBUG:
        raise HTTPException(status_code=404, detail="Not found")

    user = await _create_or_get_user(db, f"dev_{body.username}")
    token = create_access_token(str(user.id))
    return TokenResponse(access_token=token)


@router.post("/wechat-login", response_model=TokenResponse)
async def wechat_login(body: WeChatLoginRequest, db: DBSession) -> TokenResponse:
    try:
        wx_data = await exchange_code_for_openid(body.code)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid WeChat code")
    except Exception:
        raise HTTPException(status_code=502, detail="WeChat API unavailable")

    user = await _create_or_get_user(db, wx_data["openid"], wx_data.get("unionid"))
    token = create_access_token(str(user.id))
    return TokenResponse(access_token=token)
