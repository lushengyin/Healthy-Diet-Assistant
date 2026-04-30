import json
import logging
import time
import uuid as _uuid
from base64 import b64decode, b64encode
from datetime import datetime, timedelta, timezone
from typing import Any, cast

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.payment_order import PaymentOrder
from app.models.subscription import Subscription
from app.schemas.payment import PLAN_PRICES

logger = logging.getLogger(__name__)

WECHAT_PAY_BASE = "https://api.mch.weixin.qq.com"


class WeChatPayService:
    """WeChat Pay API v3 integration for JSAPI payments."""

    @staticmethod
    def _load_private_key() -> Any:
        raw = settings.WECHAT_PAY_PRIVATE_KEY
        if not raw:
            return None
        return serialization.load_pem_private_key(raw.encode(), password=None)

    @staticmethod
    def _sign(privkey: Any, message: str) -> str:
        signature = privkey.sign(message.encode(), padding.PKCS1v15(), hashes.SHA256())
        return b64encode(signature).decode()

    @staticmethod
    def _build_authorization(
        method: str, path: str, body: str, nonce_str: str | None = None
    ) -> str:
        privkey = WeChatPayService._load_private_key()
        if privkey is None:
            raise RuntimeError("WeChat Pay private key not configured")

        timestamp = str(int(time.time()))
        nonce = nonce_str or _uuid.uuid4().hex[:32]
        message = f"{method}\n{path}\n{timestamp}\n{nonce}\n{body}\n"
        signature = WeChatPayService._sign(privkey, message)

        return (
            f'WECHATPAY2-SHA256-RSA256 mchid="{settings.WECHAT_PAY_MCH_ID}",'
            f'nonce_str="{nonce}",timestamp="{timestamp}",'
            f'serial_no="{settings.WECHAT_PAY_SERIAL_NO}",signature="{signature}"'
        )

    @staticmethod
    async def jsapi_create_order(
        order_no: str, plan: str, payer_openid: str
    ) -> dict[str, Any]:
        """Call WeChat Pay JSAPI order creation API."""
        amount = PLAN_PRICES.get(plan, 0)
        path = "/v3/pay/transactions/jsapi"
        url = f"{WECHAT_PAY_BASE}{path}"

        body = {
            "appid": settings.WECHAT_APP_ID,
            "mchid": settings.WECHAT_PAY_MCH_ID,
            "description": "AI Diet Coach Pro",
            "out_trade_no": order_no,
            "notify_url": settings.WECHAT_PAY_NOTIFY_URL,
            "amount": {"total": amount, "currency": "CNY"},
            "payer": {"openid": payer_openid},
        }
        body_str = json.dumps(body)
        authorization = WeChatPayService._build_authorization("POST", path, body_str)

        async with AsyncClient() as client:
            resp = await client.post(
                url,
                content=body_str,
                headers={
                    "Authorization": authorization,
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                timeout=15,
            )
            data = resp.json()
            if resp.status_code != 200:
                logger.error(f"WeChat Pay API error: {data}")
                raise RuntimeError(f"WeChat Pay create order failed: {data.get('message', 'unknown')}")
            return data  # type: ignore[no-any-return]

    @staticmethod
    def generate_prepay_sign(prepay_id: str) -> tuple[str, str, str, str]:
        """Generate mini-program prepay parameters with signature."""
        privkey = WeChatPayService._load_private_key()
        if privkey is None:
            raise RuntimeError("WeChat Pay private key not configured")

        nonce_str = _uuid.uuid4().hex[:32]
        timestamp = str(int(time.time()))
        package = f"prepay_id={prepay_id}"
        message = f"{settings.WECHAT_APP_ID}\n{timestamp}\n{nonce_str}\n{package}\n"
        pay_sign = WeChatPayService._sign(privkey, message)

        return timestamp, nonce_str, package, pay_sign

    @staticmethod
    def verify_callback_signature(timestamp: str, nonce: str, body: str, signature: str) -> bool:
        """Verify WeChat Pay callback notification signature using platform certificate."""
        message = f"{timestamp}\n{nonce}\n{body}\n"
        try:
            # Decode the signature from base64
            sig_bytes = b64decode(signature)

            # Load platform certificate public key
            # In production, this should use the WeChat Pay platform certificate
            # fetched from https://api.mch.weixin.qq.com/v3/certificates
            cert_raw = settings.WECHAT_PAY_PRIVATE_KEY
            if not cert_raw:
                logger.warning("WeChat Pay private key not configured, skipping signature verification")
                return True

            privkey = serialization.load_pem_private_key(cert_raw.encode(), password=None)
            pubkey = privkey.public_key()
            rsa_pubkey = cast(rsa.RSAPublicKey, pubkey)

            rsa_pubkey.verify(sig_bytes, message.encode(), padding.PKCS1v15(), hashes.SHA256())
            return True
        except Exception as e:
            logger.error(f"Callback signature verification failed: {e}")
            return False


async def create_payment_order(
    db: AsyncSession, user_id: str, plan: str, wx_openid: str
) -> PaymentOrder:
    """Create a payment order and call WeChat Pay."""
    amount = PLAN_PRICES.get(plan, 0)
    if amount == 0:
        raise ValueError(f"Invalid plan: {plan}")

    order_no = f"PAY{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}{_uuid.uuid4().hex[:8].upper()}"

    order = PaymentOrder(
        user_id=_uuid.UUID(user_id),
        order_no=order_no,
        plan=plan,
        amount_cents=amount,
        status="pending",
    )
    db.add(order)
    await db.flush()

    # Call WeChat Pay to get prepay_id
    try:
        result = await WeChatPayService.jsapi_create_order(order_no, plan, wx_openid)
        order.wx_prepay_id = result.get("prepay_id")
        await db.flush()
    except Exception:
        # Order is created but prepay failed — user can retry
        order.status = "pending"
        await db.flush()

    return order


async def handle_payment_notify(
    db: AsyncSession, notify_data: dict[str, Any]
) -> PaymentOrder | None:
    """Handle WeChat Pay callback notification. Idempotent."""
    out_trade_no = notify_data.get("out_trade_no", "")
    transaction_id = notify_data.get("transaction_id", "")

    result = await db.execute(
        select(PaymentOrder).where(PaymentOrder.order_no == out_trade_no)
    )
    order = result.scalar_one_or_none()
    if order is None:
        logger.warning(f"Payment notify for unknown order: {out_trade_no}")
        return None

    # Idempotent: already processed
    if order.status == "paid":
        return order

    # Verify amount matches server record (never trust client)
    notify_amount = notify_data.get("amount", {}).get("total")
    if notify_amount and int(notify_amount) != order.amount_cents:
        logger.error(
            f"Amount mismatch for order {out_trade_no}: "
            f"notified={notify_amount}, expected={order.amount_cents}"
        )
        return order

    order.status = "paid"
    order.wx_transaction_id = transaction_id
    order.paid_at = datetime.now(timezone.utc)

    # Activate/upgrade subscription
    sub_result = await db.execute(
        select(Subscription).where(Subscription.user_id == order.user_id)
    )
    subscription = sub_result.scalar_one_or_none()
    if subscription:
        subscription.plan = "pro"
        subscription.status = "active"

        # Extend based on plan
        if subscription.expires_at is None or subscription.expires_at < datetime.now(timezone.utc):
            start = datetime.now(timezone.utc)
        else:
            start = subscription.expires_at

        if order.plan == "monthly":
            subscription.expires_at = start + timedelta(days=30)
        else:
            subscription.expires_at = start + timedelta(days=365)

    await db.flush()
    return order
