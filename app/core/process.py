from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings

logger = logging.getLogger(__name__)

# Registry of running processes: task_id -> ProcessHandle
_running: dict[int, "ProcessHandle"] = {}
_running_lock = threading.Lock()

# WebSocket subscribers: task_id -> set of asyncio.Queue
_ws_subscribers: dict[int, set[asyncio.Queue]] = {}
_ws_lock = threading.Lock()


class ProcessHandle:
    """Wraps a subprocess.Popen for a spider task."""

    def __init__(self, task_id: int, spider_id: int, proc: subprocess.Popen, db_url: str):
        self.task_id = task_id
        self.spider_id = spider_id
        self.proc = proc
        self.db_url = db_url
        self.cancelled = False

    @property
    def pid(self) -> int | None:
        return self.proc.pid


def subscribe_logs(task_id: int) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue()
    with _ws_lock:
        _ws_subscribers.setdefault(task_id, set()).add(q)
    return q


def unsubscribe_logs(task_id: int, q: asyncio.Queue) -> None:
    with _ws_lock:
        subs = _ws_subscribers.get(task_id)
        if subs:
            subs.discard(q)
            if not subs:
                del _ws_subscribers[task_id]


def _broadcast_log(task_id: int, line: str) -> None:
    with _ws_lock:
        subs = _ws_subscribers.get(task_id, set()).copy()
    for q in subs:
        try:
            q.put_nowait(line)
        except asyncio.QueueFull:
            pass


def _store_log_sync(task_id: int, content: str, db_url: str) -> None:
    """Store log line to DB synchronously using a dedicated sync connection."""
    import sqlalchemy

    sync_url = db_url.replace("+asyncpg", "")
    engine = sqlalchemy.create_engine(sync_url, pool_pre_ping=True)
    with engine.connect() as conn:
        conn.execute(
            sqlalchemy.text("INSERT INTO task_logs (task_id, content) VALUES (:tid, :content)"),
            {"tid": task_id, "content": content},
        )
        conn.commit()
    engine.dispose()


def _store_result_sync(task_id: int, spider_id: int, data: dict, db_url: str) -> None:
    import sqlalchemy

    sync_url = db_url.replace("+asyncpg", "")
    engine = sqlalchemy.create_engine(sync_url, pool_pre_ping=True)
    with engine.connect() as conn:
        conn.execute(
            sqlalchemy.text("INSERT INTO results (task_id, spider_id, data) VALUES (:tid, :sid, :data)"),
            {"tid": task_id, "sid": spider_id, "data": json.dumps(data)},
        )
        conn.commit()
    engine.dispose()


def _update_task_sync(task_id: int, db_url: str, **fields) -> None:
    import sqlalchemy

    sync_url = db_url.replace("+asyncpg", "")
    engine = sqlalchemy.create_engine(sync_url, pool_pre_ping=True)
    sets = ", ".join(f"{k} = :{k}" for k in fields)
    with engine.connect() as conn:
        conn.execute(sqlalchemy.text(f"UPDATE tasks SET {sets} WHERE id = :id"), {"id": task_id, **fields})
        conn.commit()
    engine.dispose()


def _read_stream(task_id: int, spider_id: int, stream, db_url: str, log_buffer: list, is_stdout: bool = True):
    """Read subprocess stream line by line, buffer logs, detect result lines."""
    for raw_line in iter(stream.readline, ""):
        line = raw_line.rstrip("\n")
        if not line:
            continue

        # Detect JSON result lines prefixed with "##BRACHYURA_RESULT##"
        if is_stdout and line.startswith("##BRACHYURA_RESULT##"):
            json_str = line[len("##BRACHYURA_RESULT##"):]
            try:
                data = json.loads(json_str)
                _store_result_sync(task_id, spider_id, data, db_url)
            except json.JSONDecodeError:
                pass
            continue

        _broadcast_log(task_id, line)
        log_buffer.append(line)

        # Flush buffer every 50 lines
        if len(log_buffer) >= 50:
            combined = "\n".join(log_buffer)
            log_buffer.clear()
            _store_log_sync(task_id, combined, db_url)

    # Flush remaining
    if log_buffer:
        combined = "\n".join(log_buffer)
        log_buffer.clear()
        _store_log_sync(task_id, combined, db_url)


def run_task_in_thread(task_id: int, spider_id: int, cmd: str, cwd: str, env: dict[str, str]) -> None:
    """Execute spider process in current thread (called from ThreadPoolExecutor)."""
    db_url = settings.db_url
    now_str = datetime.now(timezone.utc).isoformat()
    _update_task_sync(task_id, db_url, status="running", started_at=now_str)

    try:
        proc = subprocess.Popen(
            cmd,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=cwd,
            env=env,
            text=True,
            bufsize=1,
        )
    except Exception as e:
        _update_task_sync(task_id, db_url, status="error", error=str(e), finished_at=datetime.now(timezone.utc).isoformat())
        return

    handle = ProcessHandle(task_id, spider_id, proc, db_url)
    with _running_lock:
        _running[task_id] = handle

    stdout_buf: list[str] = []
    stderr_buf: list[str] = []

    stdout_thread = threading.Thread(target=_read_stream, args=(task_id, spider_id, proc.stdout, db_url, stdout_buf, True), daemon=True)
    stderr_thread = threading.Thread(target=_read_stream, args=(task_id, spider_id, proc.stderr, db_url, stderr_buf, False), daemon=True)
    stdout_thread.start()
    stderr_thread.start()

    proc.wait()
    stdout_thread.join(timeout=5)
    stderr_thread.join(timeout=5)

    with _running_lock:
        _running.pop(task_id, None)

    finished_at = datetime.now(timezone.utc).isoformat()

    if handle.cancelled:
        final_status = "cancelled"
        _update_task_sync(task_id, db_url, status="cancelled", finished_at=finished_at)
    elif proc.returncode == 0:
        final_status = "finished"
        _update_task_sync(task_id, db_url, status="finished", finished_at=finished_at)
    else:
        final_status = "error"
        error_msg = f"Process exited with code {proc.returncode}"
        _update_task_sync(task_id, db_url, status="error", error=error_msg, finished_at=finished_at)

    _broadcast_log(task_id, f"[SYSTEM] Task finished with status: {final_status}")

    # Post-task hooks: notification + auto ETL
    _run_post_task_hooks(task_id, spider_id, final_status, error_msg if final_status == 'error' else None)


def _run_post_task_hooks(task_id: int, spider_id: int, status: str, error: str | None) -> None:
    """Run post-task hooks (notification, auto ETL) in a background thread."""
    import asyncio as _aio

    async def _hooks():
        try:
            # Send notification
            from app.services.notification_service import build_task_message, send_notification
            from app.services.export_service import run_auto_etl
            from app.database import async_session
            from app.models.setting import Setting
            from sqlalchemy import select

            async with async_session() as db:
                result = await db.execute(select(Setting).where(Setting.key == "notification"))
                setting = result.scalar_one_or_none()
                if setting and setting.value:
                    config = setting.value
                    if config.get("enabled") and status in config.get("notify_on", []):
                        title, content = build_task_message(task_id, spider_id, status, error)
                        await send_notification(config, title, content)

            # Auto ETL on success (per-spider config)
            if status == "finished":
                await run_auto_etl(task_id, spider_id)
        except Exception as exc:
            logger.error("Post-task hooks failed for task %d: %s", task_id, exc)

    try:
        loop = _aio.get_event_loop()
        if loop.is_running():
            _aio.run_coroutine_threadsafe(_hooks(), loop)
        else:
            _aio.run(_hooks())
    except RuntimeError:
        _aio.run(_hooks())


def cancel_task(task_id: int) -> bool:
    with _running_lock:
        handle = _running.get(task_id)
    if handle is None:
        return False
    handle.cancelled = True
    try:
        handle.proc.send_signal(signal.SIGTERM)
        handle.proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        handle.proc.kill()
    return True


def get_running_task_ids() -> list[int]:
    with _running_lock:
        return list(_running.keys())
