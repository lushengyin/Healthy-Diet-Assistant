from fastapi import APIRouter

from app.api.v1.ai_chat import router as ai_chat_router
from app.api.v1.auth import router as auth_router
from app.api.v1.daily_reports import router as daily_reports_router
from app.api.v1.diagnosis import router as diagnosis_router
from app.api.v1.food_records import router as food_records_router
from app.api.v1.health import router as health_router
from app.api.v1.payment import router as payment_router
from app.api.v1.subscription import router as subscription_router
from app.api.v1.users import router as users_router
from app.api.v1.weekly_reports import router as weekly_reports_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(ai_chat_router)
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(food_records_router)
api_router.include_router(daily_reports_router)
api_router.include_router(diagnosis_router)
api_router.include_router(subscription_router)
api_router.include_router(weekly_reports_router)
api_router.include_router(payment_router)
