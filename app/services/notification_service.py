"""Notification service supporting Feishu (Lark) and Telegram."""

from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


async def send_feishu(webhook_url: str, title: str, content: str) -> bool:
    """Send a message via Feishu (Lark) webhook bot."""
    payload = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": "blue",
            },
            "elements": [
                {"tag": "markdown", "content": content},
            ],
        },
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(webhook_url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            if data.get("code", 0) != 0:
                logger.warning("Feishu API returned error: %s", data)
                return False
            return True
    except Exception as exc:
        logger.error("Failed to send Feishu notification: %s", exc)
        return False


async def send_telegram(bot_token: str, chat_id: str, title: str, content: str) -> bool:
    """Send a message via Telegram Bot API."""
    text = f"*{_escape_md(title)}*\n\n{_escape_md(content)}"
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "MarkdownV2",
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            if not data.get("ok"):
                logger.warning("Telegram API returned error: %s", data)
                return False
            return True
    except Exception as exc:
        logger.error("Failed to send Telegram notification: %s", exc)
        return False


def _escape_md(text: str) -> str:
    """Escape special characters for Telegram MarkdownV2."""
    special = r"_*[]()~`>#+-=|{}.!"
    return "".join(f"\\{c}" if c in special else c for c in text)


def build_task_message(task_id: int, spider_id: int, status: str, error: str | None = None) -> tuple[str, str]:
    """Build notification title and content for a task event."""
    status_emoji = {"finished": "✅", "error": "❌", "cancelled": "⚠️"}.get(status, "ℹ️")
    title = f"{status_emoji} 爬虫任务 #{task_id} {status}"
    lines = [
        f"**任务 ID**: {task_id}",
        f"**爬虫 ID**: {spider_id}",
        f"**状态**: {status}",
    ]
    if error:
        lines.append(f"**错误**: {error}")
    content = "\n".join(lines)
    return title, content


async def send_notification(config: dict[str, Any], title: str, content: str) -> bool:
    """Dispatch notification based on channel config."""
    channel = config.get("channel")
    if channel == "feishu":
        webhook_url = config.get("feishu_webhook", "")
        if not webhook_url:
            return False
        return await send_feishu(webhook_url, title, content)
    elif channel == "telegram":
        bot_token = config.get("telegram_bot_token", "")
        chat_id = config.get("telegram_chat_id", "")
        if not bot_token or not chat_id:
            return False
        return await send_telegram(bot_token, chat_id, title, content)
    else:
        logger.debug("Notification channel '%s' not supported or disabled", channel)
        return False


async def get_notification_config() -> dict[str, Any] | None:
    """Load notification config from Settings table."""
    from sqlalchemy import select

    from app.database import async_session
    from app.models.setting import Setting

    async with async_session() as db:
        result = await db.execute(select(Setting).where(Setting.key == "notification"))
        setting = result.scalar_one_or_none()
        if setting and setting.value:
            return setting.value
    return None


async def notify_task_event(task_id: int, spider_id: int, status: str, error: str | None = None) -> None:
    """Send task notification if configured and enabled."""
    config = await get_notification_config()
    if not config or not config.get("enabled"):
        return

    # Check if this status should trigger notification
    notify_on = config.get("notify_on", ["finished", "error"])
    if status not in notify_on:
        return

    title, content = build_task_message(task_id, spider_id, status, error)
    ok = await send_notification(config, title, content)
    if ok:
        logger.info("Notification sent for task %d (%s)", task_id, status)
    else:
        logger.warning("Failed to send notification for task %d", task_id)
