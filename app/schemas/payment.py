import uuid
from datetime import datetime

from pydantic import BaseModel, Field


PLAN_PRICES: dict[str, int] = {
    "monthly": 1990,  # ¥19.90
    "yearly": 9900,  # ¥99.00
}


class CreateOrderRequest(BaseModel):
    plan: str = Field(..., pattern="^(monthly|yearly)$")


class CreateOrderResponse(BaseModel):
    order_no: str
    prepay_id: str | None = None
    app_id: str
    time_stamp: str
    nonce_str: str
    package: str
    sign_type: str
    pay_sign: str
    amount_cents: int


class OrderStatusResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    order_no: str
    plan: str
    amount_cents: int
    status: str
    wx_prepay_id: str | None = None
    wx_transaction_id: str | None = None
    paid_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
