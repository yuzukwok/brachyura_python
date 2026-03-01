from __future__ import annotations

import asyncio
import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import Header

from app.core.idempotency import check_and_store, make_auto_key
from app.core.process import cancel_task, subscribe_logs, unsubscribe_logs
from app.core.security import get_current_user
from app.database import get_db
from app.models.result import Result
from app.models.task import Task, TaskLog
from app.schemas.schemas import PaginatedResponse, ResultOut, TaskCreate, TaskLogOut, TaskOut
from app.services.export_service import etl_to_postgres, export_results_excel
from app.services.task_service import create_and_enqueue_task

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.get("", response_model=PaginatedResponse)
async def list_tasks(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=1000),
    spider_id: int | None = None,
    task_status: str | None = Query(None, alias="status"),
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    q = select(Task)
    cq = select(func.count(Task.id))
    if spider_id is not None:
        q = q.where(Task.spider_id == spider_id)
        cq = cq.where(Task.spider_id == spider_id)
    if task_status:
        q = q.where(Task.status == task_status)
        cq = cq.where(Task.status == task_status)
    total = (await db.execute(cq)).scalar() or 0
    result = await db.execute(q.offset((page - 1) * size).limit(size).order_by(Task.id.desc()))
    return PaginatedResponse(total=total, data=[TaskOut.model_validate(t) for t in result.scalars().all()])


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(task_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    task = await db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    body: TaskCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
    x_idempotency_key: str | None = Header(default=None, alias="X-Idempotency-Key"),
):
    from app.models.spider import Spider

    spider = await db.get(Spider, body.spider_id)
    if not spider:
        raise HTTPException(status_code=404, detail="Spider not found")

    # Resolve idempotency key: client-supplied or auto-generated
    idem_key = x_idempotency_key or make_auto_key(
        user_id=current_user.id,
        spider_id=body.spider_id,
        extra=f"{body.cmd}:{body.param}:{body.priority}",
    )

    # Phase 1: pre-check (before creating the task)
    from app.core.queue import get_redis
    import json
    try:
        r = get_redis()
        redis_key = f"brachyura:idempotency:{idem_key}"
        existing_raw = await r.get(redis_key)
        if existing_raw:
            existing_task_id = int(json.loads(existing_raw))
            existing_task = await db.get(Task, existing_task_id)
            if existing_task:
                return existing_task
    except Exception:
        pass  # Redis unavailable, proceed normally

    task = await create_and_enqueue_task(db, spider, cmd=body.cmd, param=body.param, priority=body.priority)

    # Store idempotency entry after successful creation
    await check_and_store(idem_key, task.id)
    return task


@router.post("/{task_id}/cancel", response_model=dict)
async def cancel(task_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    task = await db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status not in ("pending", "running"):
        raise HTTPException(status_code=400, detail="Task is not running")
    cancelled = cancel_task(task_id)
    if not cancelled:
        task.status = "cancelled"
        await db.commit()
    return {"ok": True}


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(task_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    task = await db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status in ("running",):
        raise HTTPException(status_code=400, detail="Cannot delete a running task")
    await db.delete(task)
    await db.commit()


# ── Logs ──

@router.get("/{task_id}/logs", response_model=PaginatedResponse)
async def get_logs(
    task_id: int,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    total = (await db.execute(select(func.count(TaskLog.id)).where(TaskLog.task_id == task_id))).scalar() or 0
    result = await db.execute(
        select(TaskLog).where(TaskLog.task_id == task_id).order_by(TaskLog.id).offset((page - 1) * size).limit(size)
    )
    return PaginatedResponse(total=total, data=[TaskLogOut.model_validate(l) for l in result.scalars().all()])


@router.websocket("/{task_id}/logs/ws")
async def logs_ws(websocket: WebSocket, task_id: int):
    await websocket.accept()
    q = subscribe_logs(task_id)
    try:
        while True:
            try:
                line = await asyncio.wait_for(q.get(), timeout=30)
                await websocket.send_text(line)
            except asyncio.TimeoutError:
                # Send ping to keep alive
                await websocket.send_text("")
    except WebSocketDisconnect:
        pass
    finally:
        unsubscribe_logs(task_id, q)


# ── Results ──

@router.get("/{task_id}/results", response_model=PaginatedResponse)
async def get_results(
    task_id: int,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    total = (await db.execute(select(func.count(Result.id)).where(Result.task_id == task_id))).scalar() or 0
    result = await db.execute(
        select(Result).where(Result.task_id == task_id).order_by(Result.id).offset((page - 1) * size).limit(size)
    )
    return PaginatedResponse(total=total, data=[ResultOut.model_validate(r) for r in result.scalars().all()])


# ── Export CSV ──

@router.get("/{task_id}/export")
async def export_csv(task_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    result = await db.execute(select(Result).where(Result.task_id == task_id).order_by(Result.id))
    rows = result.scalars().all()
    if not rows:
        raise HTTPException(status_code=404, detail="No results to export")

    # Collect all keys
    all_keys: list[str] = []
    seen_keys: set[str] = set()
    for r in rows:
        for k in r.data.keys():
            if k not in seen_keys:
                all_keys.append(k)
                seen_keys.add(k)

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=all_keys)
    writer.writeheader()
    for r in rows:
        writer.writerow({k: r.data.get(k, "") for k in all_keys})

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=task_{task_id}_results.csv"},
    )


# ── Export Excel ──

@router.get("/{task_id}/export/excel")
async def export_excel(task_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    try:
        xlsx_bytes = await export_results_excel(db, task_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return StreamingResponse(
        iter([xlsx_bytes]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=task_{task_id}_results.xlsx"},
    )


# ── ETL to PostgreSQL ──

class ETLRequest(BaseModel):
    dsn: str
    target_table: str
    unique_keys: list[str]
    column_mapping: dict[str, str] | None = None


@router.post("/{task_id}/etl")
async def run_etl(
    task_id: int,
    body: ETLRequest,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    try:
        result = await etl_to_postgres(
            db, task_id, body.dsn, body.target_table, body.unique_keys, body.column_mapping
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"ETL failed: {e}")
