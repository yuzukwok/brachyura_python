from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.database import get_db
from app.models.schedule import Schedule
from app.schemas.schemas import PaginatedResponse, ScheduleCreate, ScheduleOut, ScheduleUpdate
from app.services.scheduler_service import add_schedule, remove_schedule

router = APIRouter(prefix="/api/schedules", tags=["schedules"])


@router.get("", response_model=PaginatedResponse)
async def list_schedules(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    total = (await db.execute(select(func.count(Schedule.id)))).scalar() or 0
    result = await db.execute(select(Schedule).offset((page - 1) * size).limit(size).order_by(Schedule.id.desc()))
    return PaginatedResponse(total=total, data=[ScheduleOut.model_validate(s) for s in result.scalars().all()])


@router.get("/{schedule_id}", response_model=ScheduleOut)
async def get_schedule(schedule_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    schedule = await db.get(Schedule, schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    return schedule


@router.post("", response_model=ScheduleOut, status_code=status.HTTP_201_CREATED)
async def create_schedule(body: ScheduleCreate, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    schedule = Schedule(**body.model_dump())
    db.add(schedule)
    await db.commit()
    await db.refresh(schedule)
    if schedule.enabled:
        add_schedule(schedule.id, schedule.spider_id, schedule.cron)
    return schedule


@router.put("/{schedule_id}", response_model=ScheduleOut)
async def update_schedule(schedule_id: int, body: ScheduleUpdate, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    schedule = await db.get(Schedule, schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")

    was_enabled = schedule.enabled
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(schedule, field, value)
    await db.commit()
    await db.refresh(schedule)

    # Update scheduler
    if schedule.enabled:
        add_schedule(schedule.id, schedule.spider_id, schedule.cron)
    elif was_enabled and not schedule.enabled:
        remove_schedule(schedule.id)

    return schedule


@router.post("/{schedule_id}/enable", response_model=ScheduleOut)
async def enable_schedule(schedule_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    schedule = await db.get(Schedule, schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    schedule.enabled = True
    await db.commit()
    await db.refresh(schedule)
    add_schedule(schedule.id, schedule.spider_id, schedule.cron)
    return schedule


@router.post("/{schedule_id}/disable", response_model=ScheduleOut)
async def disable_schedule(schedule_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    schedule = await db.get(Schedule, schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    schedule.enabled = False
    await db.commit()
    await db.refresh(schedule)
    remove_schedule(schedule.id)
    return schedule


@router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_schedule(schedule_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    schedule = await db.get(Schedule, schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    remove_schedule(schedule.id)
    await db.delete(schedule)
    await db.commit()
