"""stg_run.signal_schema 默认值升级到 5（C1/C3 风控）

Revision ID: 0020_signal_schema_v5
Revises: 0019_drop_legacy_state
Create Date: 2026-11-30
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0020_signal_schema_v5"
down_revision: str | None = "0019_drop_legacy_state"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "stg_run",
        "signal_schema",
        server_default="5",
        existing_type=sa.SmallInteger(),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "stg_run",
        "signal_schema",
        server_default="4",
        existing_type=sa.SmallInteger(),
        existing_nullable=False,
    )
