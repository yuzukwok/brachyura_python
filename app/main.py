from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.config import settings
from app.core.proxy_pool import start_proxy_checker, start_proxy_fetcher, stop_proxy_checker
from app.core.queue import close_redis
from app.core.runner import get_priority_runner, shutdown_executor
from app.core.security import hash_password
from app.database import async_session, engine
from app.models import Base
from app.models.user import User
from app.services.scheduler_service import start_scheduler, stop_scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-5s [%(name)s] %(message)s")
logger = logging.getLogger("brachyura")


async def _ensure_admin():
    """Create default admin user if none exists."""
    async with async_session() as db:
        result = await db.execute(select(User).where(User.role == "admin").limit(1))
        if result.scalar_one_or_none() is None:
            admin = User(username="admin", password_hash=hash_password("admin"), role="admin")
            db.add(admin)
            await db.commit()
            logger.info("Created default admin user (admin/admin)")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await _ensure_admin()
    start_scheduler()
    start_proxy_checker()
    start_proxy_fetcher()
    get_priority_runner().start()
    logger.info("Brachyura server started on %s:%d", settings.host, settings.port)
    yield
    # Shutdown
    stop_scheduler()
    stop_proxy_checker()
    await get_priority_runner().stop()
    shutdown_executor()
    await close_redis()
    await engine.dispose()
    logger.info("Brachyura server stopped")


app = FastAPI(
    title="Brachyura",
    version="1.0.0",
    description="Brachyura — Spider Management Platform (Python Edition)",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
from app.api.accounts import router as accounts_router
from app.api.ai import router as ai_router
from app.api.auth import router as auth_router
from app.api.projects import router as projects_router
from app.api.proxies import router as proxies_router
from app.api.schedules import router as schedules_router
from app.api.spiders import router as spiders_router
from app.api.stats import router as stats_router
from app.api.tasks import router as tasks_router
from app.api.users import router as users_router
from app.api.notifications import router as notifications_router

app.include_router(auth_router)
app.include_router(users_router)
app.include_router(projects_router)
app.include_router(spiders_router)
app.include_router(tasks_router)
app.include_router(schedules_router)
app.include_router(proxies_router)
app.include_router(stats_router)
app.include_router(ai_router)
app.include_router(notifications_router)
app.include_router(accounts_router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=True)
