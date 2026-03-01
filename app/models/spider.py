from __future__ import annotations

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Spider(Base, TimestampMixin):
    __tablename__ = "spiders"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    cmd: Mapped[str] = mapped_column(String(512), default="python main.py")
    param: Mapped[str | None] = mapped_column(String(512))
    description: Mapped[str | None] = mapped_column(Text)
    etl_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    use_proxy: Mapped[bool] = mapped_column(default=False)  # 是否启用代理池代理
    # Optional linked account; cookies injected into subprocess env at runtime
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)
