"""add_accounts_table_and_spider_account_fk

Revision ID: a2b3c4d5e6f7
Revises: ef9632e83d37
Create Date: 2026-03-01 10:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a2b3c4d5e6f7'
down_revision: Union[str, None] = 'ef9632e83d37'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS accounts (
            id SERIAL PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            platform VARCHAR(50) NOT NULL,
            login_type VARCHAR(20) NOT NULL DEFAULT 'cookie',
            cookie_str TEXT,
            browser_state_path VARCHAR(500),
            status VARCHAR(20) NOT NULL DEFAULT 'active',
            notes TEXT,
            created_at TIMESTAMPTZ DEFAULT now(),
            updated_at TIMESTAMPTZ DEFAULT now()
        )
    """)
    op.execute("ALTER TABLE spiders ADD COLUMN IF NOT EXISTS account_id INTEGER REFERENCES accounts(id) ON DELETE SET NULL")


def downgrade() -> None:
    op.execute("ALTER TABLE spiders DROP COLUMN IF EXISTS account_id")
    op.execute("DROP TABLE IF EXISTS accounts")
