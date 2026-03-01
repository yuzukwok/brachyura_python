"""Redis-backed idempotency helpers.

借鉴 Firecrawl idempotency-middleware (Lua 原子 SET NX)：
客户端可在请求头中传 X-Idempotency-Key；若省略，系统自动根据
(user_id, spider_id, param) hash 生成一个确定性 key。

同一 key 在 TTL 内的第二次请求直接返回第一次的 task_id，
响应体含 `idempotent: true`，HTTP 200（不是 409）。
"""
from __future__ import annotations

import hashlib
import json
import logging

from app.core.queue import get_redis

logger = logging.getLogger(__name__)

IDEMPOTENCY_PREFIX = "brachyura:idempotency:"
IDEMPOTENCY_TTL = 300  # seconds


def make_auto_key(user_id: int, spider_id: int, extra: str = "") -> str:
    """Generate a deterministic idempotency key from request parameters."""
    raw = f"{user_id}:{spider_id}:{extra}"
    return hashlib.sha256(raw.encode()).hexdigest()


async def check_and_store(key: str, task_id: int) -> tuple[bool, int]:
    """Atomically check for an existing entry; store if absent.

    Returns (was_duplicate, existing_or_new_task_id).

    Uses Redis SET NX (set if not exists) for atomicity — same pattern
    as Firecrawl's Lua-based idempotency middleware.
    """
    redis_key = f"{IDEMPOTENCY_PREFIX}{key}"
    try:
        r = get_redis()
        # SET NX: only set if key does not exist; returns True if set (new), None/False if already existed
        was_set = await r.set(redis_key, json.dumps(task_id), nx=True, ex=IDEMPOTENCY_TTL)
        if was_set:
            # New entry — not a duplicate
            return False, task_id
        else:
            # Already exists — fetch stored task_id
            existing_raw = await r.get(redis_key)
            existing_id = json.loads(existing_raw) if existing_raw else task_id
            return True, int(existing_id)
    except Exception as exc:
        # Redis unavailable — skip idempotency check silently
        logger.warning("Idempotency check failed (Redis error): %s", exc)
        return False, task_id
