"""Spider task runner.

Two execution paths:
1. `submit_task()` — direct ThreadPoolExecutor submission (used as Redis fallback).
2. `PriorityRunner` — asyncio background loop that polls the Redis priority queue
   and feeds tasks into the thread pool in priority order.

借鉴 Firecrawl NuQ + team-semaphore 模式：Redis sorted set 做优先级调度，
ThreadPoolExecutor 作为实际执行层，中间加一个 asyncio 协调层。
"""
from __future__ import annotations

import asyncio
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.config import settings
from app.core.process import run_task_in_thread

logger = logging.getLogger(__name__)

_executor: ThreadPoolExecutor | None = None
_priority_runner: PriorityRunner | None = None


def get_executor() -> ThreadPoolExecutor:
    global _executor
    if _executor is None:
        _executor = ThreadPoolExecutor(max_workers=settings.max_runners, thread_name_prefix="spider-runner")
    return _executor


def shutdown_executor() -> None:
    global _executor
    if _executor:
        _executor.shutdown(wait=False, cancel_futures=True)
        _executor = None


def submit_task(
    task_id: int,
    spider_id: int,
    cmd: str,
    proxy_url: str | None = None,
    cookies: str | None = None,
) -> None:
    """Direct submission to thread pool (bypasses Redis queue)."""
    cwd = str(Path(settings.workspace_dir) / str(spider_id))
    env = _build_env(spider_id, task_id, cwd, proxy_url, cookies)
    executor = get_executor()
    executor.submit(run_task_in_thread, task_id, spider_id, cmd, cwd, env)
    logger.info("Submitted task %d for spider %d (direct)", task_id, spider_id)


def _build_env(
    spider_id: int,
    task_id: int,
    cwd: str,
    proxy_url: str | None,
    cookies: str | None = None,
) -> dict:
    from app.utils.user_agent import get_user_agent

    env = os.environ.copy()
    env["BRACHYURA_TASK_ID"] = str(task_id)
    env["BRACHYURA_SPIDER_ID"] = str(spider_id)
    env["BRACHYURA_RESULT_DIR"] = cwd

    # Make brachyura / brachyura_sdk importable inside spider subprocesses
    sdk_dir = str(Path(__file__).resolve().parent.parent / "sdk")
    existing_path = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{sdk_dir}:{existing_path}" if existing_path else sdk_dir

    # Inject a randomised User-Agent; spiders can read via get_user_agent()
    env["BRACHYURA_USER_AGENT"] = get_user_agent()

    if proxy_url:
        env["HTTP_PROXY"] = proxy_url
        env["HTTPS_PROXY"] = proxy_url
        env["BRACHYURA_PROXY_URL"] = proxy_url

    if cookies:
        env["BRACHYURA_COOKIES"] = cookies

    return env


# ── Priority Runner ────────────────────────────────────────────────────────────

class PriorityRunner:
    """Asyncio background loop: poll Redis priority queue → submit to thread pool.

    Polls every `poll_interval` seconds. When the thread pool is saturated
    (all workers busy) it backs off to avoid busy-waiting.
    """

    def __init__(self, poll_interval: float = 0.5) -> None:
        self.poll_interval = poll_interval
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run(), name="priority-runner")
            logger.info("PriorityRunner started (poll_interval=%.1fs)", self.poll_interval)

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("PriorityRunner stopped")

    async def _run(self) -> None:
        from app.core.queue import dequeue_task

        while True:
            try:
                item = await dequeue_task()
                if item is None:
                    await asyncio.sleep(self.poll_interval)
                    continue

                task_id, payload = item
                spider_id = int(payload["spider_id"])
                cmd = str(payload["cmd"])
                proxy_url = payload.get("proxy_url") or None
                cookies = payload.get("cookies") or None

                cwd = str(Path(settings.workspace_dir) / str(spider_id))
                env = _build_env(spider_id, task_id, cwd, proxy_url, cookies)

                executor = get_executor()
                executor.submit(run_task_in_thread, task_id, spider_id, cmd, cwd, env)
                logger.info("PriorityRunner dispatched task %d for spider %d", task_id, spider_id)

            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.exception("PriorityRunner error: %s", exc)
                await asyncio.sleep(2)


def get_priority_runner() -> PriorityRunner:
    global _priority_runner
    if _priority_runner is None:
        _priority_runner = PriorityRunner()
    return _priority_runner
