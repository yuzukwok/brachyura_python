"""merge_task_priority_and_task_definition

Revision ID: c4d5e6f7a8b9
Revises: a1b2c3d4e5f6, b3c4d5e6f7a8
Create Date: 2026-03-01 13:00:00.000000
"""
from typing import Sequence, Union

revision: str = 'c4d5e6f7a8b9'
down_revision: Union[str, tuple] = ('a1b2c3d4e5f6', 'b3c4d5e6f7a8')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
