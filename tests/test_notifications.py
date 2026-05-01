import uuid
from collections.abc import AsyncGenerator, Generator
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import AsyncClient

from app.core.deps import get_current_user, get_db
from app.main import app
from app.models.notification import NotificationSetting
from app.models.user import User
from app.services.notification import NotificationService


def make_user() -> User:
    now = datetime.now(timezone.utc)
    return User(
        id=uuid.uuid4(),
        wx_openid="openid_notify",
        wx_unionid=None,
        nickname="NotifyUser",
        avatar_url=None,
        status="active",
        created_at=now,
        updated_at=now,
    )


def make_setting(user_id: uuid.UUID) -> NotificationSetting:
    now = datetime.now(timezone.utc)
    return NotificationSetting(
        id=uuid.uuid4(),
        user_id=user_id,
        record_reminder_enabled=True,
        daily_summary_enabled=True,
        weekly_report_enabled=True,
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def notify_user() -> User:
    return make_user()


@pytest.fixture
def mock_db_session() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def override_notification_deps(
    mock_db_session: AsyncMock,
    notify_user: User,
) -> Generator[None, None, None]:
    async def override_get_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db_session

    async def override_get_current_user() -> User:
        return notify_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    yield
    app.dependency_overrides.clear()


class TestNotificationSettingsAPI:
    @pytest.mark.asyncio
    async def test_get_notification_settings(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        notify_user: User,
        override_notification_deps: None,
    ) -> None:
        setting = make_setting(notify_user.id)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = setting
        mock_db_session.execute.return_value = mock_result

        resp = await async_client.get(
            "/api/v1/me/notification-settings",
            headers={"Authorization": "Bearer fake_token"},
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["user_id"] == str(notify_user.id)
        assert data["record_reminder_enabled"] is True
        assert data["daily_summary_enabled"] is True
        assert data["weekly_report_enabled"] is True

    @pytest.mark.asyncio
    async def test_update_notification_settings(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        notify_user: User,
        override_notification_deps: None,
    ) -> None:
        setting = make_setting(notify_user.id)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = setting
        mock_db_session.execute.return_value = mock_result

        resp = await async_client.put(
            "/api/v1/me/notification-settings",
            headers={"Authorization": "Bearer fake_token"},
            json={"record_reminder_enabled": False},
        )

        assert resp.status_code == 200
        assert resp.json()["record_reminder_enabled"] is False
        mock_db_session.commit.assert_called_once()


class TestNotificationService:
    @pytest.mark.asyncio
    async def test_send_notification_respects_daily_limit(
        self,
        mock_db_session: AsyncMock,
        notify_user: User,
    ) -> None:
        sender = AsyncMock()
        service = NotificationService(sender=sender)

        count_result = MagicMock()
        count_result.scalar_one.return_value = 2
        mock_db_session.execute.return_value = count_result

        sent = await service.send_notification(
            mock_db_session,
            notify_user,
            notification_type="record_reminder",
            title="午餐记录提醒",
            content="🍽️ 午餐吃了什么？说句话记录一下吧～",
            template_id="tmpl_record",
            page="pages/records/records",
        )

        assert sent is False
        sender.send.assert_not_called()
        mock_db_session.add.assert_called_once()
        added_log = mock_db_session.add.call_args.args[0]
        assert added_log.send_status == "skipped"

    @pytest.mark.asyncio
    async def test_send_failure_is_logged(
        self,
        mock_db_session: AsyncMock,
        notify_user: User,
    ) -> None:
        sender = AsyncMock()
        sender.send.side_effect = ValueError("template missing")
        service = NotificationService(sender=sender)

        count_result = MagicMock()
        count_result.scalar_one.return_value = 0
        mock_db_session.execute.return_value = count_result

        sent = await service.send_notification(
            mock_db_session,
            notify_user,
            notification_type="daily_summary",
            title="今日饮食总结已生成",
            content="今天的饮食总结准备好了",
            template_id="",
            page="pages/report/report",
        )

        assert sent is False
        mock_db_session.add.assert_called_once()
        added_log = mock_db_session.add.call_args.args[0]
        assert added_log.send_status == "failed"
        assert "template missing" in str(added_log.error_message)

    @pytest.mark.asyncio
    async def test_record_reminder_only_when_meal_missing(
        self,
        mock_db_session: AsyncMock,
        notify_user: User,
    ) -> None:
        sender = AsyncMock()
        service = NotificationService(sender=sender)
        setting = make_setting(notify_user.id)

        settings_result = MagicMock()
        settings_result.scalar_one_or_none.return_value = setting
        meal_result = MagicMock()
        meal_result.scalar_one_or_none.return_value = None
        count_result = MagicMock()
        count_result.scalar_one.return_value = 0
        mock_db_session.execute.side_effect = [settings_result, meal_result, count_result]

        sent = await service.send_record_reminder_if_needed(
            mock_db_session, notify_user, "lunch"
        )

        assert sent is True
        sender.send.assert_awaited_once()
        mock_db_session.add.assert_called_once()
        added_log = mock_db_session.add.call_args.args[0]
        assert added_log.type == "record_reminder"

    @pytest.mark.asyncio
    async def test_record_reminder_skips_when_meal_exists(
        self,
        mock_db_session: AsyncMock,
        notify_user: User,
    ) -> None:
        sender = AsyncMock()
        service = NotificationService(sender=sender)
        setting = make_setting(notify_user.id)

        settings_result = MagicMock()
        settings_result.scalar_one_or_none.return_value = setting
        meal_result = MagicMock()
        meal_result.scalar_one_or_none.return_value = uuid.uuid4()
        mock_db_session.execute.side_effect = [settings_result, meal_result]

        sent = await service.send_record_reminder_if_needed(
            mock_db_session, notify_user, "dinner"
        )

        assert sent is False
        sender.send.assert_not_called()
