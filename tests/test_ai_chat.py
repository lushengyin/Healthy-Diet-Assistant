import uuid
from collections.abc import AsyncGenerator, Generator
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

from app.core.deps import get_current_subscription, get_current_user, get_db
from app.main import app
from app.models.subscription import Subscription
from app.models.user import User
from app.services.ai_chat import build_chat_context, build_chat_prompt


def make_user_with_profile() -> User:
    from app.models.user import UserProfile

    user = User(
        id=uuid.uuid4(),
        wx_openid="test_openid_chat",
        wx_unionid=None,
        nickname="TestChatter",
        avatar_url=None,
        status="active",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    user.profile = UserProfile(
        id=uuid.uuid4(),
        user_id=user.id,
        gender="female",
        age=25,
        height_cm=165.0,
        weight_kg=58.0,
        goal="lose_fat",
        activity_level="lightly_active",
        allergies={"牛奶": True},
        preferences={"低糖": True},
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    return user


@pytest.fixture
def test_user_with_profile() -> User:
    return make_user_with_profile()


@pytest.fixture
def mock_db_session() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def override_deps(
    mock_db_session: AsyncMock, test_user_with_profile: User
) -> Generator[None, None, None]:
    async def override_get_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db_session

    async def override_get_current_user() -> User:
        return test_user_with_profile

    async def override_get_current_subscription() -> Subscription:
        now = datetime.now(timezone.utc)
        return Subscription(
            id=uuid.uuid4(),
            user_id=test_user_with_profile.id,
            plan="pro",
            status="active",
            started_at=now,
            expires_at=None,
            created_at=now,
            updated_at=now,
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_current_subscription] = override_get_current_subscription
    yield
    app.dependency_overrides.clear()


class TestBuildChatContext:
    def test_includes_profile_info(self, test_user_with_profile: User) -> None:
        context = build_chat_context(
            test_user_with_profile,
            "我今天吃得好吗？",
            [],
            [],
        )
        assert "减脂" in context
        assert "女" in context
        assert "25岁" in context
        assert "牛奶" in context
        assert "低糖" in context

    def test_includes_question(self, test_user_with_profile: User) -> None:
        context = build_chat_context(
            test_user_with_profile,
            "蛋白质够了吗？",
            [],
            [],
        )
        assert "蛋白质够了吗？" in context

    def test_includes_today_records(self, test_user_with_profile: User) -> None:
        records = [
            {
                "meal_type": "lunch",
                "raw_text": "鸡胸肉沙拉",
                "calories_est": 350,
            }
        ]
        context = build_chat_context(
            test_user_with_profile,
            "test",
            records,
            [],
        )
        assert "鸡胸肉沙拉" in context
        assert "午餐" in context
        assert "350" in context

    def test_includes_recent_dates(self, test_user_with_profile: User) -> None:
        context = build_chat_context(
            test_user_with_profile,
            "test",
            [],
            ["2026-04-30", "2026-04-29"],
        )
        assert "2026-04-30" in context
        assert "2026-04-29" in context

    def test_empty_profile_handled(self) -> None:
        user = User(
            id=uuid.uuid4(),
            wx_openid="test_minimal",
            wx_unionid=None,
            nickname=None,
            avatar_url=None,
            status="active",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        user.profile = None
        context = build_chat_context(user, "hello", [], [])
        assert "暂无详细信息" in context


class TestBuildChatPrompt:
    def test_includes_context(self) -> None:
        prompt = build_chat_prompt("test context")
        assert "test context" in prompt
        assert "小谷" in prompt

    def test_includes_constraints(self) -> None:
        prompt = build_chat_prompt("context")
        assert "related_to_today" in prompt
        assert "disclaimer" in prompt
        assert "150字" in prompt


class TestChatEndpoint:
    @pytest.mark.asyncio
    async def test_chat_success(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps: None,
    ) -> None:
        mock_redis = AsyncMock()
        mock_redis.get.return_value = None
        mock_redis.incr.return_value = 1
        mock_redis.expire.return_value = None

        with patch(
            "app.services.subscription.get_redis",
            new_callable=AsyncMock,
        ) as mock_get_redis:
            mock_get_redis.return_value = mock_redis

            with patch(
                "app.api.v1.ai_chat.ai_chat_service.chat",
                new_callable=AsyncMock,
            ) as mock_chat:
                mock_chat.return_value = {
                    "answer": "今天蛋白质摄入不错，继续保持！",
                    "related_to_today": True,
                    "disclaimer": None,
                }

                resp = await async_client.post(
                    "/api/v1/ai/chat",
                    json={"question": "我今天蛋白质吃够了吗？"},
                    headers={"Authorization": "Bearer fake_token"},
                )

                assert resp.status_code == 200
                data = resp.json()
                assert data["answer"] == "今天蛋白质摄入不错，继续保持！"
                assert data["related_to_today"] is True
                assert data["disclaimer"] is None

    @pytest.mark.asyncio
    async def test_chat_with_disclaimer(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps: None,
    ) -> None:
        mock_redis = AsyncMock()
        mock_redis.get.return_value = None
        mock_redis.incr.return_value = 1
        mock_redis.expire.return_value = None

        with patch(
            "app.services.subscription.get_redis",
            new_callable=AsyncMock,
        ) as mock_get_redis:
            mock_get_redis.return_value = mock_redis

            with patch(
                "app.api.v1.ai_chat.ai_chat_service.chat",
                new_callable=AsyncMock,
            ) as mock_chat:
                mock_chat.return_value = {
                    "answer": "建议你咨询医生",
                    "related_to_today": False,
                    "disclaimer": "此为营养建议，涉及医疗问题请咨询专业医生",
                }

                resp = await async_client.post(
                    "/api/v1/ai/chat",
                    json={"question": "我有糖尿病能吃水果吗？"},
                    headers={"Authorization": "Bearer fake_token"},
                )

                assert resp.status_code == 200
                data = resp.json()
                assert data["disclaimer"] is not None
                assert "医疗" in data["disclaimer"]

    @pytest.mark.asyncio
    async def test_chat_quota_exceeded(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps: None,
    ) -> None:
        mock_redis = AsyncMock()
        mock_redis.get.return_value = "20"

        with patch(
            "app.services.subscription.get_redis",
            new_callable=AsyncMock,
        ) as mock_get_redis:
            mock_get_redis.return_value = mock_redis

            resp = await async_client.post(
                "/api/v1/ai/chat",
                json={"question": "测试问题"},
                headers={"Authorization": "Bearer fake_token"},
            )

            assert resp.status_code == 429

    @pytest.mark.asyncio
    async def test_chat_ai_unavailable(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps: None,
    ) -> None:
        mock_redis = AsyncMock()
        mock_redis.get.return_value = None
        mock_redis.incr.return_value = 1
        mock_redis.expire.return_value = None

        with patch(
            "app.services.subscription.get_redis",
            new_callable=AsyncMock,
        ) as mock_get_redis:
            mock_get_redis.return_value = mock_redis

            with patch(
                "app.api.v1.ai_chat.ai_chat_service.chat",
                new_callable=AsyncMock,
            ) as mock_chat:
                mock_chat.return_value = {
                    "answer": "小谷暂时无法回答，请稍后再试",
                    "related_to_today": False,
                    "disclaimer": None,
                    "ai_unavailable": True,
                }

                resp = await async_client.post(
                    "/api/v1/ai/chat",
                    json={"question": "测试问题"},
                    headers={"Authorization": "Bearer fake_token"},
                )

                assert resp.status_code == 200
                data = resp.json()
                assert "无法回答" in data["answer"]

    @pytest.mark.asyncio
    async def test_chat_empty_question(
        self,
        async_client: AsyncClient,
        override_deps: None,
    ) -> None:
        resp = await async_client.post(
            "/api/v1/ai/chat",
            json={"question": ""},
            headers={"Authorization": "Bearer fake_token"},
        )

        assert resp.status_code == 422
