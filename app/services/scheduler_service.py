from __future__ import annotations

import logging
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from app.config import settings

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None


def get_scheduler() -> BackgroundScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = BackgroundScheduler()
    return _scheduler


def start_scheduler() -> None:
    scheduler = get_scheduler()
    if scheduler.running:
        return
    # Load existing schedules from DB
    _load_schedules_sync()
    scheduler.start()
    logger.info("Scheduler started")


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def _load_schedules_sync() -> None:
    import sqlalchemy

    sync_url = settings.db_url.replace("+asyncpg", "")
    engine = sqlalchemy.create_engine(sync_url, pool_pre_ping=True)
    with engine.connect() as conn:
        rows = conn.execute(sqlalchemy.text("SELECT id, spider_id, cron, enabled FROM schedules WHERE enabled = true")).fetchall()
    engine.dispose()

    scheduler = get_scheduler()
    for row in rows:
        schedule_id, spider_id, cron_expr, enabled = row
        try:
            _add_job(scheduler, schedule_id, spider_id, cron_expr)
        except Exception:
            logger.exception("Failed to add schedule %d", schedule_id)


def _add_job(scheduler: BackgroundScheduler, schedule_id: int, spider_id: int, cron_expr: str) -> None:
    job_id = f"schedule_{schedule_id}"
    parts = cron_expr.strip().split()
    if len(parts) == 5:
        trigger = CronTrigger(minute=parts[0], hour=parts[1], day=parts[2], month=parts[3], day_of_week=parts[4])
    elif len(parts) == 6:
        trigger = CronTrigger(second=parts[0], minute=parts[1], hour=parts[2], day=parts[3], month=parts[4], day_of_week=parts[5])
    else:
        raise ValueError(f"Invalid cron expression: {cron_expr}")

    scheduler.add_job(_trigger_spider, trigger, id=job_id, args=[spider_id], replace_existing=True)
    logger.info("Added schedule job %s for spider %d: %s", job_id, spider_id, cron_expr)


def _get_random_proxy_sync(sync_url: str) -> str | None:
    """Fetch a random active proxy using a sync DB connection (safe to call from threads)."""
    import random
    import sqlalchemy

    engine = sqlalchemy.create_engine(sync_url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            rows = conn.execute(sqlalchemy.text(
                "SELECT protocol, host, port, username, password, success_count "
                "FROM proxies WHERE status='active' ORDER BY success_count DESC LIMIT 20"
            )).fetchall()
    finally:
        engine.dispose()

    if not rows:
        return None
    weights = [max(r[5], 1) for r in rows]
    chosen = random.choices(rows, weights=weights, k=1)[0]
    protocol, host, port, username, password, _ = chosen
    auth = f"{username}:{password}@" if username else ""
    return f"{protocol}://{auth}{host}:{port}"


def _trigger_spider(spider_id: int) -> None:
    """Triggered by APScheduler — creates a task for the spider."""
    import sqlalchemy

    from app.core.runner import submit_task

    sync_url = settings.db_url.replace("+asyncpg", "")
    engine = sqlalchemy.create_engine(sync_url, pool_pre_ping=True)
    with engine.connect() as conn:
        row = conn.execute(sqlalchemy.text("SELECT id, cmd, spider_type, use_proxy FROM spiders WHERE id = :id"), {"id": spider_id}).fetchone()
        if not row:
            logger.warning("Spider %d not found for scheduled run", spider_id)
            engine.dispose()
            return
        _, cmd, spider_type, use_proxy = row
        result = conn.execute(
            sqlalchemy.text(
                "INSERT INTO tasks (spider_id, cmd, status, source) "
                "VALUES (:sid, :cmd, 'pending', 'scheduled') RETURNING id"
            ),
            {"sid": spider_id, "cmd": cmd},
        )
        task_id = result.scalar()
        conn.commit()
    engine.dispose()

    # 仅在爬虫启用代理池时才获取代理
    proxy_url = _get_random_proxy_sync(sync_url) if use_proxy else None

    submit_task(task_id=task_id, spider_id=spider_id, cmd=cmd, spider_type=spider_type, proxy_url=proxy_url)
    logger.info("Scheduled task %d created for spider %d", task_id, spider_id)


def add_schedule(schedule_id: int, spider_id: int, cron_expr: str) -> None:
    scheduler = get_scheduler()
    _add_job(scheduler, schedule_id, spider_id, cron_expr)


def remove_schedule(schedule_id: int) -> None:
    scheduler = get_scheduler()
    job_id = f"schedule_{schedule_id}"
    if scheduler.get_job(job_id):
        scheduler.remove_job(job_id)
        logger.info("Removed schedule job %s", job_id)
