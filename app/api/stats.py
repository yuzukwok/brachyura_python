from __future__ import annotations

import platform
from datetime import date, timedelta

import psutil
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cost_tracking import LLM_USAGE_KEY_PREFIX
from app.core.security import get_current_user
from app.database import get_db
from app.models.project import Project
from app.models.proxy import Proxy
from app.models.result import Result
from app.models.setting import Setting
from app.models.spider import Spider
from app.models.task import Task
from app.schemas.schemas import DailyTaskStats, SettingOut, SettingUpdate, StatsOverview

router = APIRouter(prefix="/api", tags=["stats & system"])


# ── Stats ──

@router.get("/stats/overview", response_model=StatsOverview)
async def stats_overview(db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    projects = (await db.execute(select(func.count(Project.id)))).scalar() or 0
    spiders = (await db.execute(select(func.count(Spider.id)))).scalar() or 0
    tasks = (await db.execute(select(func.count(Task.id)))).scalar() or 0
    results = (await db.execute(select(func.count(Result.id)))).scalar() or 0
    active_proxies = (await db.execute(select(func.count(Proxy.id)).where(Proxy.status == "active"))).scalar() or 0
    return StatsOverview(projects=projects, spiders=spiders, tasks=tasks, results=results, active_proxies=active_proxies)


@router.get("/stats/tasks/daily", response_model=list[DailyTaskStats])
async def stats_daily(days: int = 30, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    result = await db.execute(
        text("""
            SELECT
                DATE_TRUNC('day', created_at)::date AS d,
                COUNT(*) AS total,
                COUNT(*) FILTER (WHERE status = 'finished') AS finished,
                COUNT(*) FILTER (WHERE status = 'error') AS error
            FROM tasks
            WHERE created_at >= NOW() - MAKE_INTERVAL(days => :days)
            GROUP BY d
            ORDER BY d
        """),
        {"days": days},
    )
    return [DailyTaskStats(date=str(row[0]), total=row[1], finished=row[2], error=row[3]) for row in result.fetchall()]


# ── System info ──

@router.get("/system-info")
async def system_info(_=Depends(get_current_user)):
    mem = psutil.virtual_memory()
    return {
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "cpu_count": psutil.cpu_count(),
        "cpu_percent": psutil.cpu_percent(interval=0.1),
        "memory_total": mem.total,
        "memory_used": mem.used,
        "memory_percent": mem.percent,
        "disk_usage": {p.mountpoint: psutil.disk_usage(p.mountpoint)._asdict() for p in psutil.disk_partitions() if "cdrom" not in p.opts},
    }


# ── Settings ──

@router.get("/settings", response_model=list[SettingOut])
async def list_settings(db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    result = await db.execute(select(Setting).order_by(Setting.key))
    return [SettingOut.model_validate(s) for s in result.scalars().all()]


@router.get("/settings/{key}", response_model=SettingOut)
async def get_setting(key: str, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    result = await db.execute(select(Setting).where(Setting.key == key))
    setting = result.scalar_one_or_none()
    if not setting:
        raise HTTPException(status_code=404, detail="Setting not found")
    return setting


@router.put("/settings/{key}", response_model=SettingOut)
async def upsert_setting(key: str, body: SettingUpdate, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    result = await db.execute(select(Setting).where(Setting.key == key))
    setting = result.scalar_one_or_none()
    if setting:
        setting.value = body.value
    else:
        setting = Setting(key=key, value=body.value)
        db.add(setting)
    await db.commit()
    await db.refresh(setting)
    return setting


# ── AI Usage ──

@router.get("/ai/usage")
async def ai_usage(
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """Return daily LLM cost statistics for the last N days.

    Each entry: { date, prompt_tokens, completion_tokens, total_tokens,
                  estimated_cost_usd, calls, last_model }
    Also returns aggregate totals.
    """
    today = date.today()
    rows = []
    total_cost = 0.0
    total_tokens = 0

    for delta in range(days - 1, -1, -1):
        d = today - timedelta(days=delta)
        key = f"{LLM_USAGE_KEY_PREFIX}{d.isoformat()}"
        result = await db.execute(select(Setting).where(Setting.key == key))
        setting = result.scalar_one_or_none()
        if setting and setting.value:
            entry = dict(setting.value)
            entry["date"] = d.isoformat()
            rows.append(entry)
            total_cost += entry.get("estimated_cost_usd", 0.0)
            total_tokens += entry.get("total_tokens", 0)
        else:
            rows.append({
                "date": d.isoformat(),
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "estimated_cost_usd": 0.0,
                "calls": 0,
            })

    return {
        "days": days,
        "total_estimated_cost_usd": round(total_cost, 6),
        "total_tokens": total_tokens,
        "data": rows,
    }
