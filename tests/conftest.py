import uuid
from collections.abc import AsyncGenerator
from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.security import create_access_token
from app.main import app
from app.models.user import User


@pytest.fixture
def test_user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def test_user(test_user_id: uuid.UUID) -> User:
    return User(
        id=test_user_id,
        wx_openid="test_openid_123",
        wx_unionid="test_unionid_456",
        nickname="TestUser",
        avatar_url="https://example.com/avatar.png",
        status="active",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


@pytest.fixture
def auth_token(test_user_id: uuid.UUID) -> str:
    return create_access_token(str(test_user_id))


@pytest.fixture
async def async_client() -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
