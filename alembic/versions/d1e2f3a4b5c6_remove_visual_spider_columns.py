"""remove_visual_spider_columns

Revision ID: d1e2f3a4b5c6
Revises: c4d5e6f7a8b9
Create Date: 2026-03-02 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd1e2f3a4b5c6'
down_revision: Union[str, None] = 'c4d5e6f7a8b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE spiders DROP COLUMN IF EXISTS spider_type")
    op.execute("ALTER TABLE spiders DROP COLUMN IF EXISTS task_definition")


def downgrade() -> None:
    op.execute("ALTER TABLE spiders ADD COLUMN IF NOT EXISTS spider_type VARCHAR(16) NOT NULL DEFAULT 'script'")
    op.execute("ALTER TABLE spiders ADD COLUMN IF NOT EXISTS task_definition JSONB")
