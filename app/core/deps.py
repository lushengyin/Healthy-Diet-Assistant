import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.subscription import Subscription
from app.models.user import User
from app.services.subscription import SubscriptionService

__all__ = [
    "CurrentSubscription",
    "CurrentUser",
    "DBSession",
    "get_current_subscription",
    "get_current_user",
    "get_db",
]

DBSession = Annotated[AsyncSession, Depends(get_db)]

security_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security_scheme)],
    db: DBSession,
) -> User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Not authenticated"
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token"
            )
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token"
        )

    result = await db.execute(
        select(User).options(joinedload(User.profile)).where(User.id == uuid.UUID(user_id))
    )
    user = result.unique().scalar_one_or_none()
    if user is None or user.status != "active":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive"
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_current_subscription(
    current_user: CurrentUser,
    db: DBSession,
) -> Subscription:
    return await SubscriptionService.ensure_free_subscription(db, str(current_user.id))


CurrentSubscription = Annotated[Subscription, Depends(get_current_subscription)]
