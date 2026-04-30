from collections.abc import AsyncGenerator, Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient

from app.core.deps import get_db
from app.main import app
from app.models.user import User


@pytest.fixture
def mock_db_session() -> AsyncMock:
    session = AsyncMock()
    return session


@pytest.fixture
def override_dependencies(mock_db_session: AsyncMock) -> Generator[None, None, None]:
    async def override_get_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db_session

    app.dependency_overrides[get_db] = override_get_db
    yield
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_wechat_login_new_user(
    async_client: AsyncClient, mock_db_session: AsyncMock, override_dependencies: None
) -> None:
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_db_session.execute.return_value = mock_result

    with patch(
        "app.api.v1.auth.exchange_code_for_openid",
        return_value={"openid": "new_openid", "unionid": "new_unionid"},
    ):
        resp = await async_client.post(
            "/api/v1/auth/wechat-login", json={"code": "test_code"}
        )

    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    mock_db_session.add.assert_called()  # Called for user + subscription
    mock_db_session.flush.assert_called()


@pytest.mark.asyncio
async def test_wechat_login_existing_user(
    async_client: AsyncClient,
    mock_db_session: AsyncMock,
    test_user: User,
    override_dependencies: None,
) -> None:
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = test_user
    mock_db_session.execute.return_value = mock_result

    with patch(
        "app.api.v1.auth.exchange_code_for_openid",
        return_value={"openid": "test_openid_123"},
    ):
        resp = await async_client.post(
            "/api/v1/auth/wechat-login", json={"code": "test_code"}
        )

    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    mock_db_session.add.assert_not_called()


@pytest.mark.asyncio
async def test_wechat_login_invalid_code(
    async_client: AsyncClient, mock_db_session: AsyncMock, override_dependencies: None
) -> None:
    with patch(
        "app.api.v1.auth.exchange_code_for_openid",
        side_effect=ValueError("invalid code"),
    ):
        resp = await async_client.post(
            "/api/v1/auth/wechat-login", json={"code": "bad_code"}
        )

    assert resp.status_code == 400
    assert resp.json()["detail"] == "Invalid WeChat code"


@pytest.mark.asyncio
async def test_wechat_login_api_unavailable(
    async_client: AsyncClient, mock_db_session: AsyncMock, override_dependencies: None
) -> None:
    with patch(
        "app.api.v1.auth.exchange_code_for_openid",
        side_effect=Exception("timeout"),
    ):
        resp = await async_client.post(
            "/api/v1/auth/wechat-login", json={"code": "test_code"}
        )

    assert resp.status_code == 502
    assert resp.json()["detail"] == "WeChat API unavailable"
