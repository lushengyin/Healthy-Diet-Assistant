import uuid
from collections.abc import AsyncGenerator, Generator
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import AsyncClient

from app.core.deps import get_current_subscription, get_current_user, get_db
from app.main import app
from app.models.food_record import FoodRecord
from app.models.subscription import Subscription
from app.models.user import User


@pytest.fixture
def test_subscription(test_user_id: uuid.UUID) -> Subscription:
    now = datetime.now(timezone.utc)
    return Subscription(
        id=uuid.uuid4(),
        user_id=test_user_id,
        plan="free",
        status="active",
        started_at=now,
        expires_at=None,
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def mock_db_session() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def override_dependencies(
    mock_db_session: AsyncMock, test_user: User, test_subscription: Subscription
) -> Generator[None, None, None]:
    async def override_get_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db_session

    async def override_get_current_user() -> User:
        return test_user

    async def override_get_current_subscription() -> Subscription:
        return test_subscription

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_current_subscription] = override_get_current_subscription
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def sample_record(test_user: User) -> FoodRecord:
    now = datetime.now(timezone.utc)
    return FoodRecord(
        id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        user_id=test_user.id,
        meal_type="lunch",
        raw_text="吃了宫保鸡丁和米饭",
        parsed_foods=None,
        nutrition=None,
        calories_est=None,
        protein_est=None,
        carbs_est=None,
        fat_est=None,
        fiber_est=None,
        health_score=None,
        ai_confidence=None,
        recorded_at=now,
        created_at=now,
        updated_at=now,
    )


@pytest.mark.asyncio
async def test_create_food_record(
    async_client: AsyncClient,
    mock_db_session: AsyncMock,
    override_dependencies: None,
) -> None:
    async def _mock_refresh(instance: object) -> None:
        from app.models.food_record import FoodRecord
        if isinstance(instance, FoodRecord):
            now = datetime.now(timezone.utc)
            instance.id = uuid.uuid4()
            instance.created_at = now
            instance.updated_at = now

    mock_db_session.refresh.side_effect = _mock_refresh

    resp = await async_client.post(
        "/api/v1/food-records",
        headers={"Authorization": "Bearer fake_token"},
        json={"raw_text": "吃了宫保鸡丁", "meal_type": "lunch"},
    )

    assert resp.status_code == 201
    data = resp.json()
    assert "id" in data
    assert data["raw_text"] == "吃了宫保鸡丁"
    assert data["meal_type"] == "lunch"
    mock_db_session.add.assert_called_once()
    mock_db_session.flush.assert_called()


@pytest.mark.asyncio
async def test_create_food_record_invalid_meal_type(
    async_client: AsyncClient,
    override_dependencies: None,
) -> None:
    resp = await async_client.post(
        "/api/v1/food-records",
        headers={"Authorization": "Bearer fake_token"},
        json={"raw_text": "吃了宫保鸡丁", "meal_type": "supper"},
    )

    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_get_today_records_empty(
    async_client: AsyncClient,
    mock_db_session: AsyncMock,
    override_dependencies: None,
) -> None:
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_db_session.execute.return_value = mock_result

    resp = await async_client.get(
        "/api/v1/food-records/today",
        headers={"Authorization": "Bearer fake_token"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["breakfast"] == []
    assert data["lunch"] == []
    assert data["dinner"] == []
    assert data["snack"] == []


@pytest.mark.asyncio
async def test_get_today_records_with_data(
    async_client: AsyncClient,
    mock_db_session: AsyncMock,
    sample_record: FoodRecord,
    override_dependencies: None,
) -> None:
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [sample_record]
    mock_db_session.execute.return_value = mock_result

    resp = await async_client.get(
        "/api/v1/food-records/today",
        headers={"Authorization": "Bearer fake_token"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert len(data["lunch"]) == 1
    assert data["lunch"][0]["meal_type"] == "lunch"
    assert data["lunch"][0]["raw_text"] == "吃了宫保鸡丁和米饭"


@pytest.mark.asyncio
async def test_list_food_records(
    async_client: AsyncClient,
    mock_db_session: AsyncMock,
    sample_record: FoodRecord,
    override_dependencies: None,
) -> None:
    mock_count_result = MagicMock()
    mock_count_result.scalar_one.return_value = 1
    mock_records_result = MagicMock()
    mock_records_result.scalars.return_value.all.return_value = [sample_record]

    mock_db_session.execute.side_effect = [mock_count_result, mock_records_result]

    resp = await async_client.get(
        "/api/v1/food-records",
        headers={"Authorization": "Bearer fake_token"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert data["page"] == 1
    assert len(data["items"]) == 1


@pytest.mark.asyncio
async def test_get_food_record_by_id(
    async_client: AsyncClient,
    mock_db_session: AsyncMock,
    sample_record: FoodRecord,
    override_dependencies: None,
) -> None:
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = sample_record
    mock_db_session.execute.return_value = mock_result

    resp = await async_client.get(
        f"/api/v1/food-records/{sample_record.id}",
        headers={"Authorization": "Bearer fake_token"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == str(sample_record.id)
    assert data["meal_type"] == "lunch"
    assert data["raw_text"] == "吃了宫保鸡丁和米饭"


@pytest.mark.asyncio
async def test_get_food_record_not_found(
    async_client: AsyncClient,
    mock_db_session: AsyncMock,
    override_dependencies: None,
) -> None:
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_db_session.execute.return_value = mock_result

    resp = await async_client.get(
        f"/api/v1/food-records/{uuid.uuid4()}",
        headers={"Authorization": "Bearer fake_token"},
    )

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Record not found"


@pytest.mark.asyncio
async def test_update_food_record(
    async_client: AsyncClient,
    mock_db_session: AsyncMock,
    sample_record: FoodRecord,
    override_dependencies: None,
) -> None:
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = sample_record
    mock_db_session.execute.return_value = mock_result

    resp = await async_client.put(
        f"/api/v1/food-records/{sample_record.id}",
        headers={"Authorization": "Bearer fake_token"},
        json={"raw_text": "吃了两个鸡蛋和面包", "meal_type": "breakfast"},
    )

    assert resp.status_code == 200
    assert sample_record.raw_text == "吃了两个鸡蛋和面包"
    assert sample_record.meal_type == "breakfast"


@pytest.mark.asyncio
async def test_delete_food_record(
    async_client: AsyncClient,
    mock_db_session: AsyncMock,
    sample_record: FoodRecord,
    override_dependencies: None,
) -> None:
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = sample_record
    mock_db_session.execute.return_value = mock_result

    resp = await async_client.delete(
        f"/api/v1/food-records/{sample_record.id}",
        headers={"Authorization": "Bearer fake_token"},
    )

    assert resp.status_code == 204
    mock_db_session.delete.assert_called_once_with(sample_record)


@pytest.mark.asyncio
async def test_delete_food_record_not_found(
    async_client: AsyncClient,
    mock_db_session: AsyncMock,
    override_dependencies: None,
) -> None:
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_db_session.execute.return_value = mock_result

    resp = await async_client.delete(
        f"/api/v1/food-records/{uuid.uuid4()}",
        headers={"Authorization": "Bearer fake_token"},
    )

    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_food_records_unauthenticated(async_client: AsyncClient) -> None:
    app.dependency_overrides.clear()

    resp = await async_client.post(
        "/api/v1/food-records",
        json={"raw_text": "test", "meal_type": "lunch"},
    )
    assert resp.status_code == 403
