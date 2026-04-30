import json
import logging

from fastapi import APIRouter, Header, HTTPException, Request, status

from app.core.config import settings
from app.core.deps import CurrentUser, DBSession
from app.schemas.payment import CreateOrderRequest, CreateOrderResponse, OrderStatusResponse
from app.services.wechat_pay import (
    WeChatPayService,
    create_payment_order,
    handle_payment_notify,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/payment", tags=["payment"])


@router.post("/create-order", response_model=CreateOrderResponse)
async def create_order(
    body: CreateOrderRequest,
    db: DBSession,
    current_user: CurrentUser,
) -> CreateOrderResponse:
    """Create a payment order and return prepay info for WeChat mini-program."""
    if not current_user.wx_openid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="WeChat openid required for payment",
        )

    try:
        order = await create_payment_order(db, str(current_user.id), body.plan, str(current_user.wx_openid))
        await db.commit()
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    # Generate prepay sign for mini-program
    if order.wx_prepay_id:
        time_stamp, nonce_str, package, pay_sign = WeChatPayService.generate_prepay_sign(
            order.wx_prepay_id
        )
    else:
        # Payment order created but WeChat Pay call failed
        time_stamp = ""
        nonce_str = ""
        package = ""
        pay_sign = ""

    return CreateOrderResponse(
        order_no=order.order_no,
        prepay_id=order.wx_prepay_id,
        app_id=settings.WECHAT_APP_ID,
        time_stamp=time_stamp,
        nonce_str=nonce_str,
        package=package,
        sign_type="RSA",
        pay_sign=pay_sign,
        amount_cents=order.amount_cents,
    )


@router.post("/wechat-notify")
async def wechat_notify(
    request: Request,
    db: DBSession,
    x_wechatpay_timestamp: str = Header(..., alias="Wechatpay-Timestamp"),
    x_wechatpay_nonce: str = Header(..., alias="Wechatpay-Nonce"),
    x_wechatpay_signature: str = Header(..., alias="Wechatpay-Signature"),
    x_wechatpay_serial: str = Header(..., alias="Wechatpay-Serial"),
) -> dict[str, str]:
    """Handle WeChat Pay callback notification. Must return success or failure JSON."""
    body_str = await request.body()
    body_text = body_str.decode("utf-8")

    # Verify signature
    is_valid = WeChatPayService.verify_callback_signature(
        x_wechatpay_timestamp, x_wechatpay_nonce, body_text, x_wechatpay_signature
    )
    if not is_valid:
        logger.error("WeChat Pay callback signature verification failed")
        return {"code": "FAIL", "message": "Signature verification failed"}

    notify_data = json.loads(body_text)

    # Check decrypt if resource is present (API v3 callback has encrypted resource)
    if "resource" in notify_data:
        notify_data = notify_data["resource"]

    try:
        order = await handle_payment_notify(db, notify_data)
        await db.commit()
        if order is None:
            return {"code": "FAIL", "message": "Order not found"}
        return {"code": "SUCCESS", "message": ""}
    except Exception as e:
        logger.exception(f"Payment notify handling error: {e}")
        await db.rollback()
        return {"code": "FAIL", "message": str(e)}


@router.get("/orders/{order_no}", response_model=OrderStatusResponse)
async def get_order_status(
    order_no: str,
    db: DBSession,
    current_user: CurrentUser,
) -> OrderStatusResponse:
    """Get payment order status. Users can only query their own orders."""
    from sqlalchemy import select

    from app.models.payment_order import PaymentOrder

    result = await db.execute(
        select(PaymentOrder).where(
            PaymentOrder.order_no == order_no,
            PaymentOrder.user_id == current_user.id,
        )
    )
    order = result.scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")

    return OrderStatusResponse.model_validate(order)
