"""指数拥挤度：指数成分表 + 估值表原始情绪/换手字段（幂等）。

Revision ID: 0022_index_crowding
Revises: 0021_sector_valuation
Create Date: 2026-12-01
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0022_index_crowding"
down_revision: str | None = "0021_sector_valuation"
branch_labels = None
depends_on = None

VALUATION_TABLE = "fact_sector_valuation_daily"
INDEX_MEMBER_TABLE = "dim_index_member"


def _inspect():
    return sa.inspect(op.get_bind())


def _has_table(name: str) -> bool:
    return _inspect().has_table(name)


def _has_index(table: str, name: str) -> bool:
    if not _has_table(table):
        return False
    return any(
        item.get("name") == name
        for item in _inspect().get_indexes(table)
    )


def upgrade() -> None:
    if _has_table(VALUATION_TABLE):
        columns = {
            item["name"] for item in _inspect().get_columns(VALUATION_TABLE)
        }
        if "sentiment_raw" not in columns:
            op.add_column(
                VALUATION_TABLE,
                sa.Column("sentiment_raw", sa.Numeric(6, 2), nullable=True),
            )
        if "turnover_raw" not in columns:
            op.add_column(
                VALUATION_TABLE,
                sa.Column("turnover_raw", sa.Numeric(10, 4), nullable=True),
            )

    if not _has_table(INDEX_MEMBER_TABLE):
        op.create_table(
            INDEX_MEMBER_TABLE,
            sa.Column("index_code", sa.String(16), nullable=False),
            sa.Column("stock_code", sa.String(6), nullable=False),
            sa.Column("effective_from", sa.Date(), nullable=False),
            sa.Column("effective_to", sa.Date(), nullable=True),
            sa.Column("index_name", sa.String(50), nullable=False),
            sa.Column(
                "source", sa.String(16), nullable=False, server_default="sina"
            ),
            sa.PrimaryKeyConstraint(
                "index_code", "stock_code", "effective_from",
                name="pk_dim_index_member",
            ),
        )
    if not _has_index(INDEX_MEMBER_TABLE, "ix_dim_index_member_stock"):
        op.create_index(
            "ix_dim_index_member_stock", INDEX_MEMBER_TABLE, ["stock_code"]
        )
    if not _has_index(INDEX_MEMBER_TABLE, "ix_dim_index_member_index"):
        op.create_index(
            "ix_dim_index_member_index", INDEX_MEMBER_TABLE,
            ["index_code", "effective_from"],
        )
    if not _has_index(INDEX_MEMBER_TABLE, "ix_dim_index_member_effective_to"):
        op.create_index(
            "ix_dim_index_member_effective_to", INDEX_MEMBER_TABLE,
            ["effective_to"],
        )


def downgrade() -> None:
    if _has_table(INDEX_MEMBER_TABLE):
        for name in (
            "ix_dim_index_member_effective_to",
            "ix_dim_index_member_index",
            "ix_dim_index_member_stock",
        ):
            if _has_index(INDEX_MEMBER_TABLE, name):
                op.drop_index(name, table_name=INDEX_MEMBER_TABLE)
        op.drop_table(INDEX_MEMBER_TABLE)

    if _has_table(VALUATION_TABLE):
        columns = {
            item["name"] for item in _inspect().get_columns(VALUATION_TABLE)
        }
        if "turnover_raw" in columns:
            op.drop_column(VALUATION_TABLE, "turnover_raw")
        if "sentiment_raw" in columns:
            op.drop_column(VALUATION_TABLE, "sentiment_raw")
