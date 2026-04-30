import uuid
from collections.abc import AsyncGenerator, Generator
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient

from app.core.deps import get_current_subscription, get_current_user, get_db
from app.main import app
from app.models.subscription import Subscription
from app.models.user import User


def make_subscription(user_id: uuid.UUID, plan: str = "free") -> Subscription:
    now = datetime.now(timezone.utc)
    return Subscription(
        id=uuid.uuid4(),
        user_id=user_id,
        plan=plan,
        status="active",
        started_at=now,
        expires_at=None,
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def test_user_for_sub() -> User:
    return User(
        id=uuid.uuid4(),
        wx_openid="test_openid_sub",
        wx_unionid=None,
        nickname="SubTestUser",
        avatar_url=None,
        status="active",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


@pytest.fixture
def mock_db_session() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def free_subscription(test_user_for_sub: User) -> Subscription:
    return make_subscription(test_user_for_sub.id, plan="free")


@pytest.fixture
def pro_subscription(test_user_for_sub: User) -> Subscription:
    return make_subscription(test_user_for_sub.id, plan="pro")


@pytest.fixture
def override_deps_with_sub(
    mock_db_session: AsyncMock,
    test_user_for_sub: User,
    free_subscription: Subscription,
) -> Generator[None, None, None]:
    async def override_get_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db_session

    async def override_get_current_user() -> User:
        return test_user_for_sub

    async def override_get_current_subscription() -> Subscription:
        return free_subscription

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_current_subscription] = override_get_current_subscription
    yield
    app.dependency_overrides.clear()


class TestSubscriptionStatus:
    @pytest.mark.asyncio
    async def test_get_subscription_status_free(
        self,
        async_client: AsyncClient,
        override_deps_with_sub: None,
    ) -> None:
        with patch(
            "app.api.v1.subscription.SubscriptionService.get_quota",
            new_callable=AsyncMock,
        ) as mock_get_quota:
            mock_get_quota.side_effect = [
                (1, 3, 2),  # food_record: used=1, limit=3, remaining=2
                (0, 1, 1),  # chat: used=0, limit=1, remaining=1
            ]

            resp = await async_client.get(
                "/api/v1/subscription/status",
                headers={"Authorization": "Bearer fake_token"},
            )

            assert resp.status_code == 200
            data = resp.json()
            assert data["plan"] == "free"
            assert data["status"] == "active"
            assert data["quotas"]["food_record"]["used"] == 1
            assert data["quotas"]["food_record"]["limit"] == 3
            assert data["quotas"]["food_record"]["remaining"] == 2
            assert data["quotas"]["chat"]["used"] == 0
            assert data["quotas"]["chat"]["limit"] == 1
            assert data["quotas"]["chat"]["remaining"] == 1


class TestFoodRecordQuotaEnforcement:
    @pytest.mark.asyncio
    async def test_create_record_quota_exceeded(
        self,
        async_client: AsyncClient,
        override_deps_with_sub: None,
    ) -> None:
        with patch(
            "app.api.v1.food_records.SubscriptionService.check_and_increment",
            new_callable=AsyncMock,
        ) as mock_check:
            mock_check.return_value = (False, 3, 3, 0)

            resp = await async_client.post(
                "/api/v1/food-records",
                headers={"Authorization": "Bearer fake_token"},
                json={"raw_text": "吃了面条", "meal_type": "dinner"},
            )

            assert resp.status_code == 429
            assert "limit reached" in resp.json()["detail"].lower()


class TestFoodRecordHistoryWindow:
    @pytest.mark.asyncio
    async def test_list_records_history_window_free_allowed(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps_with_sub: None,
    ) -> None:
        mock_count = MagicMock()
        mock_count.scalar_one.return_value = 1
        mock_records = MagicMock()
        mock_records.scalars.return_value.all.return_value = []
        mock_db_session.execute.side_effect = [mock_count, mock_records]

        resp = await async_client.get(
            "/api/v1/food-records",
            headers={"Authorization": "Bearer fake_token"},
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1

    @pytest.mark.asyncio
    async def test_list_records_history_window_free_exceeded(
        self,
        async_client: AsyncClient,
        override_deps_with_sub: None,
    ) -> None:
        old_date = (date.today()).replace(year=date.today().year - 1).isoformat()

        resp = await async_client.get(
            f"/api/v1/food-records?start_date={old_date}",
            headers={"Authorization": "Bearer fake_token"},
        )

        assert resp.status_code == 429
        assert "3 days" in resp.json()["detail"]


class TestSubscriptionService:
    def test_quota_key_format(self) -> None:
        from app.services.subscription import _quota_key

        key = _quota_key("food_record", "test-user-123")
        today = date.today().strftime("%Y%m%d")
        assert key == f"quota:food_record:test-user-123:{today}"

    def test_get_limit_free(self) -> None:
        from app.services.subscription import _get_limit

        assert _get_limit("free", "food_record") == 3
        assert _get_limit("free", "chat") == 1
        assert _get_limit("free", "history_days") == 3

    def test_get_limit_pro(self) -> None:
        from app.services.subscription import _get_limit

        assert _get_limit("pro", "food_record") == 999999
        assert _get_limit("pro", "chat") == 20
        assert _get_limit("pro", "history_days") == 999999

    def test_get_history_start_date_free(self) -> None:
        from datetime import timedelta

        from app.services.subscription import SubscriptionService

        start = SubscriptionService.get_history_start_date("free")
        expected = date.today() - timedelta(days=2)  # 3 days including today
        assert start == expected

    def test_get_history_start_date_pro(self) -> None:
        from app.services.subscription import SubscriptionService

        start = SubscriptionService.get_history_start_date("pro")
        assert start is None

    @pytest.mark.asyncio
    async def test_check_and_increment_allowed(self) -> None:
        from app.services.subscription import SubscriptionService

        mock_redis = AsyncMock()
        mock_redis.get.return_value = "1"
        mock_redis.incr.return_value = 2

        with patch("app.services.subscription.get_redis") as mock_get_redis:
            mock_get_redis.return_value = mock_redis
            allowed, used, limit, remaining = await SubscriptionService.check_and_increment(
                "test-user", "food_record", "free"
            )

        assert allowed is True
        assert used == 2
        assert limit == 3
        assert remaining == 1

    @pytest.mark.asyncio
    async def test_check_and_increment_exceeded(self) -> None:
        from app.services.subscription import SubscriptionService

        mock_redis = AsyncMock()
        mock_redis.get.return_value = "3"

        with patch("app.services.subscription.get_redis") as mock_get_redis:
            mock_get_redis.return_value = mock_redis
            allowed, used, limit, remaining = await SubscriptionService.check_and_increment(
                "test-user", "food_record", "free"
            )

        assert allowed is False
        assert used == 3
        assert limit == 3
        assert remaining == 0

    @pytest.mark.asyncio
    async def test_get_quota_redis_unavailable(self) -> None:
        from app.services.subscription import SubscriptionService

        mock_redis = AsyncMock()
        mock_redis.get.side_effect = ConnectionError("Redis down")

        with patch("app.services.subscription.get_redis") as mock_get_redis:
            mock_get_redis.return_value = mock_redis
            used, limit, remaining = await SubscriptionService.get_quota(
                "test-user", "food_record", "free"
            )

        assert remaining == 999999  # Fails open
