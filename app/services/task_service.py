from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.proxy_pool import get_random_proxy_url
from app.core.queue import enqueue_task
from app.core.runner import submit_task
from app.models.account import Account
from app.models.spider import Spider
from app.models.task import Task

logger = logging.getLogger(__name__)


async def create_and_enqueue_task(
    db: AsyncSession,
    spider: Spider,
    cmd: str | None = None,
    param: str | None = None,
    priority: int = 0,
) -> Task:
    """Create a Task record and push it to the Redis priority queue.

    If Redis is unavailable the task falls back to direct ThreadPoolExecutor
    submission so the server remains functional without Redis.
    """
    actual_cmd = cmd or spider.cmd
    if param or spider.param:
        parts = [actual_cmd]
        if spider.param:
            parts.append(spider.param)
        if param:
            parts.append(param)
        actual_cmd = " ".join(parts)

    task = Task(spider_id=spider.id, cmd=actual_cmd, param=param, status="pending", priority=priority)
    db.add(task)
    await db.commit()
    await db.refresh(task)

    proxy_url = await get_random_proxy_url() if spider.use_proxy else None

    # Fetch account cookies if spider is linked to an account
    cookies: str | None = None
    if spider.account_id:
        account = await db.get(Account, spider.account_id)
        if account and account.status == "active" and account.cookie_str:
            cookies = account.cookie_str

    payload = {
        "task_id": task.id,
        "spider_id": spider.id,
        "cmd": actual_cmd,
        "proxy_url": proxy_url or "",
        "cookies": cookies or "",
    }

    pushed = await enqueue_task(task.id, payload, priority=priority)
    if not pushed:
        # Redis unavailable — fall back to direct submission
        logger.warning("Redis unavailable; submitting task %d directly to thread pool", task.id)
        submit_task(
            task_id=task.id,
            spider_id=spider.id,
            cmd=actual_cmd,
            proxy_url=proxy_url,
            cookies=cookies,
        )

    return task
