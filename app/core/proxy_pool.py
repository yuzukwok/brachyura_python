from __future__ import annotations

import logging
import random
import re
import threading
import time
from datetime import datetime, timezone

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

_check_thread: threading.Thread | None = None
_fetch_thread: threading.Thread | None = None
_stop_event = threading.Event()

# ──────────────────────── 代理健康检查 ────────────────────────


def start_proxy_checker() -> None:
    global _check_thread
    if _check_thread and _check_thread.is_alive():
        return
    _stop_event.clear()
    _check_thread = threading.Thread(target=_check_loop, daemon=True, name="proxy-checker")
    _check_thread.start()
    logger.info("Proxy checker started (interval=%ds)", settings.proxy_check_interval)


def stop_proxy_checker() -> None:
    _stop_event.set()


def _check_loop() -> None:
    import sqlalchemy

    sync_url = settings.db_url.replace("+asyncpg", "")

    while not _stop_event.is_set():
        try:
            engine = sqlalchemy.create_engine(sync_url, pool_pre_ping=True)
            with engine.connect() as conn:
                rows = conn.execute(
                    sqlalchemy.text("SELECT id, protocol, host, port, username, password FROM proxies WHERE status != 'banned'")
                ).fetchall()

            for row in rows:
                if _stop_event.is_set():
                    break
                proxy_id, protocol, host, port, username, password = row
                auth = f"{username}:{password}@" if username else ""
                proxy_url = f"{protocol}://{auth}{host}:{port}"
                _check_single(engine, proxy_id, proxy_url)

            # 检查池大小，不足时触发抓取
            if settings.proxy_fetch_enabled:
                with engine.connect() as conn:
                    count = conn.execute(
                        sqlalchemy.text("SELECT COUNT(*) FROM proxies WHERE status='active'")
                    ).scalar() or 0
                if count < settings.proxy_pool_size_min:
                    logger.info("Active proxy count (%d) < pool_size_min (%d), triggering fetch", count, settings.proxy_pool_size_min)
                    _run_proxy_fetch(engine)

            engine.dispose()
        except Exception:
            logger.exception("Proxy check loop error")

        _stop_event.wait(timeout=settings.proxy_check_interval)


def _check_single(engine, proxy_id: int, proxy_url: str) -> None:
    import sqlalchemy

    start = time.monotonic()
    try:
        with httpx.Client(proxy=proxy_url, timeout=10) as client:
            resp = client.head("https://httpbin.org/get")
        latency = (time.monotonic() - start) * 1000
        ok = resp.status_code < 500
    except Exception:
        latency = None
        ok = False

    now = datetime.now(timezone.utc).isoformat()

    with engine.connect() as conn:
        if ok:
            conn.execute(
                sqlalchemy.text(
                    "UPDATE proxies SET status='active', latency_ms=:lat, "
                    "success_count=success_count+1, check_count=check_count+1, "
                    "last_checked_at=:now WHERE id=:id"
                ),
                {"lat": latency, "now": now, "id": proxy_id},
            )
        else:
            conn.execute(
                sqlalchemy.text(
                    "UPDATE proxies SET fail_count=fail_count+1, check_count=check_count+1, "
                    "last_checked_at=:now WHERE id=:id"
                ),
                {"now": now, "id": proxy_id},
            )
            # Auto-ban after max failures
            conn.execute(
                sqlalchemy.text(
                    "UPDATE proxies SET status='banned' WHERE id=:id AND fail_count >= :max"
                ),
                {"id": proxy_id, "max": settings.proxy_max_fail},
            )
        conn.commit()


# ──────────────────────── 代理自动抓取 ────────────────────────


def start_proxy_fetcher() -> None:
    """启动代理自动抓取后台线程"""
    global _fetch_thread
    if not settings.proxy_fetch_enabled:
        logger.info("Proxy auto-fetch disabled")
        return
    if _fetch_thread and _fetch_thread.is_alive():
        return
    _stop_event.clear()
    _fetch_thread = threading.Thread(target=_fetch_loop, daemon=True, name="proxy-fetcher")
    _fetch_thread.start()
    logger.info("Proxy fetcher started (interval=%ds)", settings.proxy_fetch_interval)


def _fetch_loop() -> None:
    """定时抓取免费代理的后台循环"""
    import sqlalchemy

    sync_url = settings.db_url.replace("+asyncpg", "")

    # 首次启动立即抓取一次
    try:
        engine = sqlalchemy.create_engine(sync_url, pool_pre_ping=True)
        _run_proxy_fetch(engine)
        engine.dispose()
    except Exception:
        logger.exception("Initial proxy fetch error")

    while not _stop_event.is_set():
        _stop_event.wait(timeout=settings.proxy_fetch_interval)
        if _stop_event.is_set():
            break
        try:
            engine = sqlalchemy.create_engine(sync_url, pool_pre_ping=True)
            _run_proxy_fetch(engine)
            engine.dispose()
        except Exception:
            logger.exception("Proxy fetch loop error")


def _run_proxy_fetch(engine) -> None:
    """执行一次代理抓取 + 验证 + 入库"""
    import sqlalchemy

    from app.core.proxy_fetcher import fetch_all_proxies, validate_proxy_http, validate_proxy_https

    logger.info("ProxyFetch: starting collection from free sources...")
    raw_proxies = fetch_all_proxies()
    logger.info("ProxyFetch: collected %d raw proxies, validating...", len(raw_proxies))

    added = 0
    for item in raw_proxies:
        if _stop_event.is_set():
            break
        proxy_str = item["proxy"]
        source = item["source"]

        # 检查是否已存在
        ip, port_str = proxy_str.rsplit(":", 1)
        port = int(port_str)
        with engine.connect() as conn:
            exists = conn.execute(
                sqlalchemy.text("SELECT id FROM proxies WHERE host=:host AND port=:port LIMIT 1"),
                {"host": ip, "port": port},
            ).fetchone()
        if exists:
            continue

        # HTTP 可用性验证
        if not validate_proxy_http(proxy_str):
            continue

        # HTTPS 可用性检测
        supports_https = validate_proxy_https(proxy_str)

        now = datetime.now(timezone.utc).isoformat()
        with engine.connect() as conn:
            conn.execute(
                sqlalchemy.text(
                    "INSERT INTO proxies (protocol, host, port, status, fail_count, success_count, "
                    "check_count, last_checked_at, source, https) "
                    "VALUES (:proto, :host, :port, 'active', 0, 1, 1, :now, :source, :https)"
                ),
                {
                    "proto": "http",
                    "host": ip,
                    "port": port,
                    "now": now,
                    "source": source,
                    "https": supports_https,
                },
            )
            conn.commit()
        added += 1
        logger.debug("ProxyFetch: added %s (https=%s, source=%s)", proxy_str, supports_https, source)

    logger.info("ProxyFetch: done, added %d new proxies", added)


# ──────────────────────── 获取随机代理 ────────────────────────


async def get_random_proxy_url() -> str | None:
    """Get a random active proxy URL (weighted by success rate)."""
    from sqlalchemy import text

    from app.database import async_session

    async with async_session() as db:
        result = await db.execute(
            text("SELECT protocol, host, port, username, password, success_count FROM proxies WHERE status='active' ORDER BY success_count DESC LIMIT 20")
        )
        rows = result.fetchall()

    if not rows:
        return None

    # Weighted random: higher success_count = higher weight
    weights = [max(r[5], 1) for r in rows]
    chosen = random.choices(rows, weights=weights, k=1)[0]
    protocol, host, port, username, password, _ = chosen
    auth = f"{username}:{password}@" if username else ""
    return f"{protocol}://{auth}{host}:{port}"
