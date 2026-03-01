"""add task priority

Revision ID: a1b2c3d4e5f6
Revises: f9d5185f5b98
Create Date: 2026-03-01 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "f9d5185f5b98"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tasks",
        sa.Column("priority", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_tasks_priority", "tasks", ["priority"])
    # Remove the server default so future rows rely on ORM default
    op.alter_column("tasks", "priority", server_default=None)


def downgrade() -> None:
    op.drop_index("ix_tasks_priority", table_name="tasks")
    op.drop_column("tasks", "priority")
