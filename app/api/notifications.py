"""API endpoints for notifications configuration and testing."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.database import get_db
from app.models.setting import Setting
from app.services.notification_service import send_notification

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


class NotificationConfig(BaseModel):
    enabled: bool = False
    channel: str = ""  # "feishu" | "telegram"
    notify_on: list[str] = ["finished", "error"]
    # Feishu
    feishu_webhook: str = ""
    # Telegram
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""


class NotificationTestRequest(BaseModel):
    channel: str
    feishu_webhook: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""


@router.get("/config", response_model=NotificationConfig)
async def get_config(db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    result = await db.execute(select(Setting).where(Setting.key == "notification"))
    setting = result.scalar_one_or_none()
    if setting and setting.value:
        return NotificationConfig(**setting.value)
    return NotificationConfig()


@router.put("/config", response_model=NotificationConfig)
async def update_config(body: NotificationConfig, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    result = await db.execute(select(Setting).where(Setting.key == "notification"))
    setting = result.scalar_one_or_none()
    data = body.model_dump()
    if setting:
        setting.value = data
    else:
        setting = Setting(key="notification", value=data)
        db.add(setting)
    await db.commit()
    return body


@router.post("/test")
async def test_notification(body: NotificationTestRequest, _=Depends(get_current_user)):
    config = body.model_dump()
    ok = await send_notification(config, "🔔 测试通知", "这是一条来自 Brachyura 的测试消息。\n如果你收到了这条消息，说明通知配置正确！")
    if not ok:
        raise HTTPException(status_code=400, detail="发送失败，请检查配置")
    return {"ok": True, "message": "测试消息已发送"}
