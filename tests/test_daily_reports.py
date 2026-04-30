import uuid
from collections.abc import AsyncGenerator, Generator
from datetime import date, datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient

from app.core.deps import get_current_subscription, get_current_user, get_db
from app.main import app
from app.models.daily_report import DailyReport
from app.models.user import User
from app.services.daily_report import build_daily_report_prompt


def make_user_with_profile() -> User:
    from app.models.user import UserProfile

    user = User(
        id=uuid.uuid4(),
        wx_openid="test_openid_report",
        wx_unionid=None,
        nickname="TestReporter",
        avatar_url=None,
        status="active",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    user.profile = UserProfile(
        id=uuid.uuid4(),
        user_id=user.id,
        gender="male",
        age=28,
        height_cm=178.0,
        weight_kg=80.0,
        goal="lose_fat",
        activity_level="moderate",
        allergies=None,
        preferences=None,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    return user


def make_report_response() -> DailyReport:
    today = date.today()
    now = datetime.now(timezone.utc)
    return DailyReport(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        report_date=today,
        score=65,
        summary={"greeting": "晚上好！来看看今天的饮食总结吧", "meal_summary": {}},
        nutrition={
            "calories": {"actual": 860, "target": 2000, "unit": "kcal"},
            "protein": {"actual": 51, "target": 96, "unit": "g"},
        },
        highlights=["蛋白质摄入不错"],
        concerns=["纤维摄入不足"],
        suggestions=[{"text": "明天可以加一些粗粮和蔬菜"}],
        created_at=now,
        updated_at=now,
    )


def make_mock_redis() -> AsyncMock:
    mock_redis = AsyncMock()
    mock_redis.set.return_value = True
    mock_redis.delete.return_value = None
    return mock_redis


class TestBuildDailyReportPrompt:
    def test_includes_goal_and_foods(self) -> None:
        records = [{
            "meal_type": "lunch",
            "raw_text": "宫保鸡丁加米饭",
            "parsed_foods": [{"name": "宫保鸡丁"}, {"name": "米饭"}],
            "nutrition": {},
            "calories_est": 550,
            "protein_est": 29,
            "carbs_est": 54,
            "fat_est": 22.5,
            "fiber_est": 1.5,
        }]
        profile = {"goal": "lose_fat", "age": 28, "weight_kg": 80}
        prompt = build_daily_report_prompt(records, profile, date.today(), None)

        assert "宫保鸡丁" in prompt
        assert "减脂" in prompt
        assert "score_change设为0" in prompt

    def test_includes_yesterday_score(self) -> None:
        records: list[dict[str, Any]] = []
        profile: dict[str, Any] = {}
        prompt = build_daily_report_prompt(records, profile, date.today(), 70)

        assert "昨天" in prompt
        assert "70" in prompt

    def test_empty_records(self) -> None:
        prompt = build_daily_report_prompt([], {}, date.today(), None)
        assert isinstance(prompt, str)
        assert len(prompt) > 0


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
    from app.models.subscription import Subscription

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


class TestGenerateDailyReport:
    @pytest.mark.asyncio
    async def test_generate_success(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps: None,
    ) -> None:
        report = make_report_response()
        mock_redis = make_mock_redis()

        with patch(
            "app.api.v1.daily_reports.get_redis",
            new_callable=AsyncMock,
        ) as mock_get_redis:
            mock_get_redis.return_value = mock_redis

            with patch(
                "app.api.v1.daily_reports.daily_report_service.generate_report",
                new_callable=AsyncMock,
            ) as mock_generate:
                mock_generate.return_value = {"generated": True, "report": report}

                resp = await async_client.post(
                    "/api/v1/reports/daily/generate",
                    headers={"Authorization": "Bearer fake_token"},
                )

                assert resp.status_code == 200
                data = resp.json()
                assert data["score"] == 65
                assert data["report_date"] == date.today().isoformat()
                mock_generate.assert_called_once()

    @pytest.mark.asyncio
    async def test_generate_no_food_records(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps: None,
    ) -> None:
        mock_redis = make_mock_redis()

        with patch(
            "app.api.v1.daily_reports.get_redis",
            new_callable=AsyncMock,
        ) as mock_get_redis:
            mock_get_redis.return_value = mock_redis

            with patch(
                "app.api.v1.daily_reports.daily_report_service.generate_report",
                new_callable=AsyncMock,
            ) as mock_generate:
                mock_generate.return_value = {
                    "generated": False,
                    "reason": "No food records for today",
                }

                resp = await async_client.post(
                    "/api/v1/reports/daily/generate",
                    headers={"Authorization": "Bearer fake_token"},
                )

                assert resp.status_code == 400
                assert "No food records" in resp.json()["detail"]

    @pytest.mark.asyncio
    async def test_generate_llm_not_configured(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps: None,
    ) -> None:
        mock_redis = make_mock_redis()

        with patch(
            "app.api.v1.daily_reports.get_redis",
            new_callable=AsyncMock,
        ) as mock_get_redis:
            mock_get_redis.return_value = mock_redis

            with patch(
                "app.api.v1.daily_reports.daily_report_service.generate_report",
                new_callable=AsyncMock,
            ) as mock_generate:
                mock_generate.return_value = {
                    "generated": False,
                    "reason": "LLM not configured",
                }

                resp = await async_client.post(
                    "/api/v1/reports/daily/generate",
                    headers={"Authorization": "Bearer fake_token"},
                )

                assert resp.status_code == 500

    @pytest.mark.asyncio
    async def test_generate_duplicate_lock(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps: None,
    ) -> None:
        mock_redis = AsyncMock()
        mock_redis.set.return_value = False

        with patch(
            "app.api.v1.daily_reports.get_redis",
            new_callable=AsyncMock,
        ) as mock_get_redis:
            mock_get_redis.return_value = mock_redis

            resp = await async_client.post(
                "/api/v1/reports/daily/generate",
                headers={"Authorization": "Bearer fake_token"},
            )

            assert resp.status_code == 409
            assert "already in progress" in resp.json()["detail"]


class TestGetDailyReport:
    @pytest.mark.asyncio
    async def test_get_existing_report(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps: None,
        test_user_with_profile: User,
    ) -> None:
        today = date.today()
        report = DailyReport(
            id=uuid.uuid4(),
            user_id=test_user_with_profile.id,
            report_date=today,
            score=72,
            summary={"greeting": "晚上好！", "meal_summary": {}},
            nutrition={"calories": {"actual": 860, "target": 2000, "unit": "kcal"}},
            highlights=["蛋白质不错"],
            concerns=["纤维不够"],
            suggestions=[{"text": "多吃蔬菜"}],
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = report
        mock_db_session.execute.return_value = mock_result

        resp = await async_client.get(
            f"/api/v1/reports/daily?date={today.isoformat()}",
            headers={"Authorization": "Bearer fake_token"},
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data is not None
        assert data["score"] == 72
        assert data["report_date"] == today.isoformat()

    @pytest.mark.asyncio
    async def test_get_nonexistent_report(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps: None,
    ) -> None:
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db_session.execute.return_value = mock_result

        resp = await async_client.get(
            "/api/v1/reports/daily?date=2026-01-01",
            headers={"Authorization": "Bearer fake_token"},
        )

        assert resp.status_code == 200
        assert resp.json() is None


class TestDailyReportService:
    @pytest.mark.asyncio
    async def test_generate_report_without_records(
        self,
        test_user_with_profile: User,
    ) -> None:
        from app.services.daily_report import DailyReportService

        service = DailyReportService()
        mock_db = AsyncMock()

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_db.execute.return_value = mock_result

        result = await service.generate_report(test_user_with_profile, mock_db)
        assert result["generated"] is False
        assert result["reason"] == "No food records for today"

    @pytest.mark.asyncio
    async def test_lock_acquire_release(self) -> None:
        from app.services.daily_report import DailyReportLock

        mock_redis = AsyncMock()
        lock = DailyReportLock(mock_redis)

        mock_redis.set.return_value = True
        acquired = await lock.acquire("test-user-123", date.today())
        assert acquired is True
        mock_redis.set.assert_called_once()

        await lock.release("test-user-123", date.today())
        mock_redis.delete.assert_called_once()

    @pytest.mark.asyncio
    async def test_lock_already_held(self) -> None:
        from app.services.daily_report import DailyReportLock

        mock_redis = AsyncMock()
        lock = DailyReportLock(mock_redis)

        mock_redis.set.return_value = False
        acquired = await lock.acquire("test-user-123", date.today())
        assert acquired is False
