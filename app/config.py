from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BRACHYURA_", env_file=".env")

    # Database
    db_url: str = "postgresql+asyncpg://yuzu@localhost/brachyura"
    db_echo: bool = False

    # Workspace
    workspace_dir: str = str(Path(__file__).resolve().parent.parent / "workspace")

    # Auth / JWT
    secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440  # 24h

    # Runner
    max_runners: int = 8
    max_concurrent_tasks_per_user: int = 3  # max tasks running simultaneously per user (queue)

    # Redis (used for priority queue & idempotency)
    redis_url: str = "redis://localhost:6379/0"

    # Proxy pool
    proxy_check_interval: int = 300  # seconds between proxy health checks
    proxy_max_fail: int = 5
    proxy_fetch_interval: int = 240  # seconds between fetching new proxies (4 min)
    proxy_pool_size_min: int = 20  # trigger fetch if pool size < this
    proxy_fetch_enabled: bool = True  # enable auto-fetching free proxies

    # Server
    host: str = "0.0.0.0"
    port: int = 8000


settings = Settings()
