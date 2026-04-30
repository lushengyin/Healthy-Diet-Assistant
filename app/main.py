from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI

from app.api.router import router as api_router
from app.core.config import settings
from app.db.redis import redis_client
from app.tasks.scheduler import init_scheduler, shutdown_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    init_scheduler()
    yield
    shutdown_scheduler()
    await redis_client.close()


app = FastAPI(
    title=settings.APP_NAME,
    lifespan=lifespan,
)

app.include_router(api_router, prefix="/api")
