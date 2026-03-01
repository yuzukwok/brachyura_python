"""Redis-backed priority task queue.

借鉴 Firecrawl team-semaphore + BullMQ 模式，使用 Redis Sorted Set 实现
优先级调度：score = -priority，ZPOPMIN 始终弹出优先级最高的任务。
任务负载存储在 Redis Hash 中，TTL = 1 小时（未被消费则自动清理）。

降级策略：若 Redis 不可用，自动回退到 ThreadPoolExecutor 直接提交。
"""
from __future__ import annotations

import json
import logging
from typing import Any

import redis.asyncio as aioredis

from app.config import settings

logger = logging.getLogger(__name__)

QUEUE_KEY = "brachyura:task_queue"         # sorted set：member=task_id, score=-priority
TASK_DATA_PREFIX = "brachyura:task:"       # hash per task  key=brachyura:task:{task_id}
TASK_DATA_TTL = 3600                        # seconds — cleanup if never consumed

_redis_client: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client


async def close_redis() -> None:
    global _redis_client
    if _redis_client:
        await _redis_client.aclose()
        _redis_client = None


async def enqueue_task(task_id: int, payload: dict[str, Any], priority: int = 0) -> bool:
    """Push a task into the priority queue.

    Returns True if pushed to Redis, False if Redis is unavailable (caller
    should fall back to direct execution).
    """
    try:
        r = get_redis()
        # Store task payload as a hash
        data_key = f"{TASK_DATA_PREFIX}{task_id}"
        pipe = r.pipeline()
        pipe.hset(data_key, mapping={k: json.dumps(v) if not isinstance(v, str) else v for k, v in payload.items()})
        pipe.expire(data_key, TASK_DATA_TTL)
        # Add to sorted set; lower score = higher priority when using ZPOPMIN
        # We negate priority so ZPOPMIN returns highest-priority task first
        pipe.zadd(QUEUE_KEY, {str(task_id): -priority})
        await pipe.execute()
        logger.debug("Enqueued task %d with priority %d", task_id, priority)
        return True
    except Exception as exc:
        logger.warning("Redis unavailable, falling back to direct execution: %s", exc)
        return False


async def dequeue_task() -> tuple[int, dict[str, Any]] | None:
    """Pop the highest-priority task from the queue.

    Returns (task_id, payload) or None if the queue is empty.
    """
    try:
        r = get_redis()
        # ZPOPMIN returns [(member, score)] of lowest score (= highest priority)
        items = await r.zpopmin(QUEUE_KEY, 1)
        if not items:
            return None
        task_id_str, _score = items[0]
        task_id = int(task_id_str)

        data_key = f"{TASK_DATA_PREFIX}{task_id}"
        raw = await r.hgetall(data_key)
        if not raw:
            logger.warning("Task %d found in queue but data missing, skipping", task_id)
            return None

        payload: dict[str, Any] = {}
        for k, v in raw.items():
            try:
                payload[k] = json.loads(v)
            except (json.JSONDecodeError, TypeError):
                payload[k] = v

        # Clean up hash after successful dequeue
        await r.delete(data_key)
        return task_id, payload
    except Exception as exc:
        logger.warning("Failed to dequeue from Redis: %s", exc)
        return None


async def queue_length() -> int:
    """Return current queue depth (0 if Redis unavailable)."""
    try:
        r = get_redis()
        return await r.zcard(QUEUE_KEY)
    except Exception:
        return 0
