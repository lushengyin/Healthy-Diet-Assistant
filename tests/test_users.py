import uuid
from collections.abc import AsyncGenerator, Generator
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import AsyncClient

from app.core.deps import get_current_user, get_db
from app.main import app
from app.models.user import User, UserProfile


@pytest.fixture
def test_user_with_profile(test_user: User) -> User:
    profile = UserProfile(
        id=uuid.uuid4(),
        user_id=test_user.id,
        gender="male",
        age=28,
        height_cm=175.0,
        weight_kg=70.0,
        goal="lose_fat",
        activity_level="moderate",
        allergies={"peanuts": True},
        preferences={"likes": ["chicken", "broccoli"]},
    )
    test_user.profile = profile
    return test_user


@pytest.fixture
def mock_db_session() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def override_dependencies(
    mock_db_session: AsyncMock, test_user_with_profile: User
) -> Generator[None, None, None]:
    async def override_get_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db_session

    async def override_get_current_user() -> User:
        return test_user_with_profile

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    yield
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_get_me_authenticated(
    async_client: AsyncClient,
    test_user_with_profile: User,
    override_dependencies: None,
) -> None:
    resp = await async_client.get(
        "/api/v1/me",
        headers={"Authorization": "Bearer fake_token"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == str(test_user_with_profile.id)
    assert data["wx_openid"] == test_user_with_profile.wx_openid
    assert data["profile"] is not None
    assert data["profile"]["goal"] == "lose_fat"
    assert data["profile"]["allergies"] == {"peanuts": True}


@pytest.mark.asyncio
async def test_get_me_unauthenticated(async_client: AsyncClient) -> None:
    # Clear overrides so real auth kicks in
    app.dependency_overrides.clear()

    resp = await async_client.get("/api/v1/me")
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_update_profile(
    async_client: AsyncClient,
    mock_db_session: AsyncMock,
    test_user_with_profile: User,
    override_dependencies: None,
) -> None:
    mock_result = MagicMock()
    mock_result.scalar_one.return_value = test_user_with_profile
    mock_db_session.execute.return_value = mock_result

    resp = await async_client.put(
        "/api/v1/me/profile",
        headers={"Authorization": "Bearer fake_token"},
        json={
            "weight_kg": 68.0,
            "goal": "gain_muscle",
        },
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["profile"]["weight_kg"] == 68.0
    assert data["profile"]["goal"] == "gain_muscle"
    assert data["profile"]["gender"] == "male"  # unchanged


@pytest.mark.asyncio
async def test_update_profile_new_profile(
    async_client: AsyncClient,
    mock_db_session: AsyncMock,
    test_user: User,
    override_dependencies: None,
) -> None:
    test_user.profile = None

    async def override_get_current_user() -> User:
        return test_user

    app.dependency_overrides[get_current_user] = override_get_current_user

    mock_result = MagicMock()
    mock_result.scalar_one.return_value = test_user
    mock_db_session.execute.return_value = mock_result

    resp = await async_client.put(
        "/api/v1/me/profile",
        headers={"Authorization": "Bearer fake_token"},
        json={"gender": "female", "age": 25, "goal": "healthy_diet"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["profile"]["gender"] == "female"
    assert data["profile"]["goal"] == "healthy_diet"
    mock_db_session.add.assert_called_once()
