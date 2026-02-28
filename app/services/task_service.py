from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.proxy_pool import get_random_proxy_url
from app.core.runner import submit_task
from app.models.spider import Spider
from app.models.task import Task


async def create_and_enqueue_task(db: AsyncSession, spider: Spider, cmd: str | None = None, param: str | None = None) -> Task:
    """Create a Task record and submit it to the thread-pool runner."""
    actual_cmd = cmd or spider.cmd
    if param or spider.param:
        parts = [actual_cmd]
        if spider.param:
            parts.append(spider.param)
        if param:
            parts.append(param)
        actual_cmd = " ".join(parts)

    task = Task(spider_id=spider.id, cmd=actual_cmd, param=param, status="pending")
    db.add(task)
    await db.commit()
    await db.refresh(task)

    # 仅在爬虫启用代理池时才获取代理
    proxy_url = await get_random_proxy_url() if spider.use_proxy else None

    submit_task(
        task_id=task.id,
        spider_id=spider.id,
        cmd=actual_cmd,
        spider_type=spider.spider_type,
        proxy_url=proxy_url,
    )
    return task
