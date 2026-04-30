import uuid
from collections.abc import AsyncGenerator, Generator
from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient

from app.core.deps import get_current_subscription, get_current_user, get_db
from app.main import app
from app.models.payment_order import PaymentOrder
from app.models.subscription import Subscription
from app.models.user import User


def make_payment_order(
    user_id: uuid.UUID,
    plan: str = "monthly",
    status: str = "pending",
    prepay_id: str | None = None,
    transaction_id: str | None = None,
) -> PaymentOrder:
    now = datetime.now(timezone.utc)
    return PaymentOrder(
        id=uuid.uuid4(),
        user_id=user_id,
        order_no=f"PAY20260501000000{uuid.uuid4().hex[:8].upper()}",
        plan=plan,
        amount_cents=1990,
        status=status,
        wx_prepay_id=prepay_id,
        wx_transaction_id=transaction_id,
        paid_at=now if status == "paid" else None,
        created_at=now,
        updated_at=now,
    )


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
def test_user_for_pay() -> User:
    return User(
        id=uuid.uuid4(),
        wx_openid="test_openid_payment",
        wx_unionid=None,
        nickname="PayTestUser",
        avatar_url=None,
        status="active",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


@pytest.fixture
def mock_db_session() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def free_sub(test_user_for_pay: User) -> Subscription:
    return make_subscription(test_user_for_pay.id, plan="free")


@pytest.fixture
def override_deps_for_payment(
    mock_db_session: AsyncMock,
    test_user_for_pay: User,
    free_sub: Subscription,
) -> Generator[None, None, None]:
    async def override_get_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db_session

    async def override_get_current_user() -> User:
        return test_user_for_pay

    async def override_get_current_subscription() -> Subscription:
        return free_sub

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_current_subscription] = override_get_current_subscription
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def override_db_only(mock_db_session: AsyncMock) -> Generator[None, None, None]:
    async def override_get_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db_session

    app.dependency_overrides[get_db] = override_get_db
    yield
    app.dependency_overrides.clear()


class TestCreateOrder:
    @pytest.mark.asyncio
    async def test_create_order_monthly(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps_for_payment: None,
    ) -> None:
        order = make_payment_order(
            uuid.uuid4(),
            plan="monthly",
            status="pending",
            prepay_id="wx_prepay_test_123",
        )

        with patch(
            "app.api.v1.payment.create_payment_order",
            new_callable=AsyncMock,
        ) as mock_create, patch(
            "app.api.v1.payment.WeChatPayService.generate_prepay_sign",
            return_value=("123", "nonce", "pkg", "sign"),
        ):
            mock_create.return_value = order

            resp = await async_client.post(
                "/api/v1/payment/create-order",
                headers={"Authorization": "Bearer fake_token"},
                json={"plan": "monthly"},
            )

            assert resp.status_code == 200
            data = resp.json()
            assert data["order_no"] == order.order_no
            assert data["prepay_id"] == "wx_prepay_test_123"
            assert data["amount_cents"] == 1990
            assert data["pay_sign"] == "sign"
            assert data["sign_type"] == "RSA"

    @pytest.mark.asyncio
    async def test_create_order_yearly(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps_for_payment: None,
    ) -> None:
        order = make_payment_order(
            uuid.uuid4(),
            plan="yearly",
            status="pending",
            prepay_id="wx_prepay_test_yearly",
        )
        order.amount_cents = 9900

        with patch(
            "app.api.v1.payment.create_payment_order",
            new_callable=AsyncMock,
        ) as mock_create, patch(
            "app.api.v1.payment.WeChatPayService.generate_prepay_sign",
            return_value=("123", "nonce", "pkg", "sign"),
        ):
            mock_create.return_value = order

            resp = await async_client.post(
                "/api/v1/payment/create-order",
                headers={"Authorization": "Bearer fake_token"},
                json={"plan": "yearly"},
            )

            assert resp.status_code == 200
            data = resp.json()
            assert data["amount_cents"] == 9900

    @pytest.mark.asyncio
    async def test_create_order_invalid_plan(
        self,
        async_client: AsyncClient,
        override_deps_for_payment: None,
    ) -> None:
        resp = await async_client.post(
            "/api/v1/payment/create-order",
            headers={"Authorization": "Bearer fake_token"},
            json={"plan": "invalid_plan"},
        )

        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_create_order_no_wx_openid(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_db_only: None,
    ) -> None:
        import uuid as _uuid

        from app.core.deps import get_current_subscription

        user_no_openid = User(
            id=_uuid.uuid4(),
            wx_openid=None,
            wx_unionid=None,
            nickname="NoOpenidUser",
            avatar_url=None,
            status="active",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        sub = make_subscription(user_no_openid.id, plan="free")

        async def override_get_current_user() -> User:
            return user_no_openid

        async def override_get_current_subscription() -> Subscription:
            return sub

        app.dependency_overrides[get_current_user] = override_get_current_user
        app.dependency_overrides[get_current_subscription] = override_get_current_subscription

        try:
            resp = await async_client.post(
                "/api/v1/payment/create-order",
                headers={"Authorization": "Bearer fake_token"},
                json={"plan": "monthly"},
            )

            assert resp.status_code == 400
            assert "openid" in resp.json()["detail"].lower()
        finally:
            app.dependency_overrides.clear()


class TestWeChatNotify:
    @pytest.mark.asyncio
    async def test_wechat_notify_success(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_db_only: None,
    ) -> None:
        order = make_payment_order(
            uuid.uuid4(),
            plan="monthly",
            status="pending",
            prepay_id="wx_prepay_123",
        )
        sub = make_subscription(order.user_id, plan="free")

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.side_effect = [order, sub]
        mock_db_session.execute.return_value = mock_result

        with patch(
            "app.api.v1.payment.WeChatPayService.verify_callback_signature",
            return_value=True,
        ):
            resp = await async_client.post(
                "/api/v1/payment/wechat-notify",
                json={
                    "out_trade_no": order.order_no,
                    "transaction_id": "txn_123456",
                    "amount": {"total": 1990, "currency": "CNY"},
                },
                headers={
                    "Wechatpay-Timestamp": "1234567890",
                    "Wechatpay-Nonce": "abc123",
                    "Wechatpay-Signature": "sig123",
                    "Wechatpay-Serial": "serial123",
                },
            )

            assert resp.status_code == 200
            assert resp.json()["code"] == "SUCCESS"

    @pytest.mark.asyncio
    async def test_wechat_notify_idempotent(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_db_only: None,
    ) -> None:
        order = make_payment_order(
            uuid.uuid4(),
            plan="monthly",
            status="paid",
            prepay_id="wx_prepay_123",
        )

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = order
        mock_db_session.execute.return_value = mock_result

        with patch(
            "app.api.v1.payment.WeChatPayService.verify_callback_signature",
            return_value=True,
        ):
            resp = await async_client.post(
                "/api/v1/payment/wechat-notify",
                json={
                    "out_trade_no": order.order_no,
                    "transaction_id": "txn_123456",
                    "amount": {"total": 1990},
                },
                headers={
                    "Wechatpay-Timestamp": "1234567890",
                    "Wechatpay-Nonce": "abc123",
                    "Wechatpay-Signature": "sig123",
                    "Wechatpay-Serial": "serial123",
                },
            )

            assert resp.status_code == 200
            assert resp.json()["code"] == "SUCCESS"

    @pytest.mark.asyncio
    async def test_wechat_notify_signature_failed(
        self,
        async_client: AsyncClient,
        override_db_only: None,
    ) -> None:
        with patch(
            "app.api.v1.payment.WeChatPayService.verify_callback_signature",
            return_value=False,
        ):
            resp = await async_client.post(
                "/api/v1/payment/wechat-notify",
                json={"out_trade_no": "test", "transaction_id": "txn"},
                headers={
                    "Wechatpay-Timestamp": "1234567890",
                    "Wechatpay-Nonce": "abc123",
                    "Wechatpay-Signature": "sig123",
                    "Wechatpay-Serial": "serial123",
                },
            )

            assert resp.status_code == 200
            assert resp.json()["code"] == "FAIL"

    @pytest.mark.asyncio
    async def test_wechat_notify_order_not_found(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_db_only: None,
    ) -> None:
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db_session.execute.return_value = mock_result

        with patch(
            "app.api.v1.payment.WeChatPayService.verify_callback_signature",
            return_value=True,
        ):
            resp = await async_client.post(
                "/api/v1/payment/wechat-notify",
                json={"out_trade_no": "nonexistent", "transaction_id": "txn"},
                headers={
                    "Wechatpay-Timestamp": "1234567890",
                    "Wechatpay-Nonce": "abc123",
                    "Wechatpay-Signature": "sig123",
                    "Wechatpay-Serial": "serial123",
                },
            )

            assert resp.status_code == 200
            assert resp.json()["code"] == "FAIL"


class TestGetOrderStatus:
    @pytest.mark.asyncio
    async def test_get_order_status(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps_for_payment: None,
    ) -> None:
        order = make_payment_order(
            uuid.uuid4(),
            plan="monthly",
            status="paid",
            prepay_id="wx_prepay_123",
            transaction_id="txn_123",
        )

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = order
        mock_db_session.execute.return_value = mock_result

        resp = await async_client.get(
            f"/api/v1/payment/orders/{order.order_no}",
            headers={"Authorization": "Bearer fake_token"},
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["order_no"] == order.order_no
        assert data["status"] == "paid"

    @pytest.mark.asyncio
    async def test_get_order_status_not_found(
        self,
        async_client: AsyncClient,
        mock_db_session: AsyncMock,
        override_deps_for_payment: None,
    ) -> None:
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db_session.execute.return_value = mock_result

        resp = await async_client.get(
            "/api/v1/payment/orders/nonexistent_order",
            headers={"Authorization": "Bearer fake_token"},
        )

        assert resp.status_code == 404


class TestWeChatPayService:
    def test_plan_prices(self) -> None:
        from app.schemas.payment import PLAN_PRICES

        assert PLAN_PRICES["monthly"] == 1990
        assert PLAN_PRICES["yearly"] == 9900

    @pytest.mark.asyncio
    async def test_handle_payment_notify_activates_subscription(self) -> None:
        import uuid as _uuid

        from app.services.wechat_pay import handle_payment_notify

        user_id = _uuid.uuid4()
        order = make_payment_order(user_id, plan="monthly", status="pending")
        sub = make_subscription(user_id, plan="free")

        mock_db = AsyncMock()

        call_count = 0

        def scalar_one_or_none() -> Any:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return order
            return sub

        mock_result = MagicMock()
        mock_result.scalar_one_or_none = scalar_one_or_none
        mock_db.execute.return_value = mock_result

        result = await handle_payment_notify(mock_db, {
            "out_trade_no": order.order_no,
            "transaction_id": "txn_123",
            "amount": {"total": 1990},
        })

        assert result is not None
        assert order.status == "paid"
        assert order.wx_transaction_id == "txn_123"
        assert sub.plan == "pro"

    @pytest.mark.asyncio
    async def test_handle_payment_notify_amount_mismatch(self) -> None:
        import uuid as _uuid

        from app.services.wechat_pay import handle_payment_notify

        user_id = _uuid.uuid4()
        order = make_payment_order(user_id, plan="monthly", status="pending")

        mock_db = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = order
        mock_db.execute.return_value = mock_result

        result = await handle_payment_notify(mock_db, {
            "out_trade_no": order.order_no,
            "transaction_id": "txn_123",
            "amount": {"total": 99999},
        })

        assert result is not None
        assert order.status == "pending"
