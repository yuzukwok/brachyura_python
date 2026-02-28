from __future__ import annotations

import logging
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.config import settings
from app.core.process import run_task_in_thread

logger = logging.getLogger(__name__)

_executor: ThreadPoolExecutor | None = None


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


def submit_task(task_id: int, spider_id: int, cmd: str, spider_type: str, proxy_url: str | None = None) -> None:
    cwd = str(Path(settings.workspace_dir) / str(spider_id))
    env = os.environ.copy()
    env["BRACHYURA_TASK_ID"] = str(task_id)
    env["BRACHYURA_SPIDER_ID"] = str(spider_id)
    env["BRACHYURA_RESULT_DIR"] = cwd

    if proxy_url:
        env["HTTP_PROXY"] = proxy_url
        env["HTTPS_PROXY"] = proxy_url
        env["BRACHYURA_PROXY_URL"] = proxy_url

    if spider_type == "headless":
        env["BRACHYURA_SPIDER_TYPE"] = "headless"
        # Playwright expects PLAYWRIGHT_BROWSERS_PATH
        env.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache" / "ms-playwright"))

    executor = get_executor()
    executor.submit(run_task_in_thread, task_id, spider_id, cmd, cwd, env)
    logger.info("Submitted task %d for spider %d", task_id, spider_id)
