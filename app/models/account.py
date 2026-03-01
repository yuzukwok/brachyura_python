from __future__ import annotations

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Account(Base, TimestampMixin):
    """Stores login credentials / browser state for a social-media platform account.

    Inspired by MediaCrawler's multi-platform account management.
    A spider can be linked to an account via Spider.account_id so that
    the runner automatically injects cookies into the subprocess environment.
    """

    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    # e.g. xhs | douyin | weibo | bilibili | kuaishou | generic
    platform: Mapped[str] = mapped_column(String(50))
    # cookie | qrcode | phone
    login_type: Mapped[str] = mapped_column(String(20), default="cookie")
    # Raw cookie string, e.g. "web_session=xxx; a1=yyy"
    cookie_str: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Path to a Playwright browser context storage_state() JSON file
    browser_state_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # active | expired | disabled
    status: Mapped[str] = mapped_column(String(20), default="active")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
