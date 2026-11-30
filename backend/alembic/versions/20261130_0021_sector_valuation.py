"""板块估值与拥挤度日快照（V11，幂等迁移）。

Revision ID: 0021_sector_valuation
Revises: 0020_signal_schema_v5
Create Date: 2026-11-30

只新增 ``fact_sector_valuation_daily``，不改动既有表。缺失值一律 NULL。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0021_sector_valuation"
down_revision: str | None = "0020_signal_schema_v5"
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def _has_index(table: str, name: str) -> bool:
    if not _has_table(table):
        return False
    return any(
        item.get("name") == name
        for item in sa.inspect(op.get_bind()).get_indexes(table)
    )


def upgrade() -> None:
    if not _has_table("fact_sector_valuation_daily"):
        op.create_table(
            "fact_sector_valuation_daily",
            sa.Column("trade_date", sa.Date(), nullable=False),
            sa.Column("sector_code", sa.String(24), nullable=False),
            sa.Column("sector_name", sa.String(64), nullable=False),
            sa.Column(
                "sector_type", sa.String(16), nullable=False,
                server_default="industry",
            ),
            sa.Column("member_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("valid_pe_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("valid_pb_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("pe_not_null_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("pe_median", sa.Numeric(16, 4)),
            sa.Column("pe_p25", sa.Numeric(16, 4)),
            sa.Column("pe_p75", sa.Numeric(16, 4)),
            sa.Column("pb_median", sa.Numeric(16, 4)),
            sa.Column("pb_p25", sa.Numeric(16, 4)),
            sa.Column("pb_p75", sa.Numeric(16, 4)),
            sa.Column("dv_median", sa.Numeric(10, 4)),
            sa.Column("loss_ratio", sa.Numeric(6, 4)),
            sa.Column("pe_percentile", sa.SmallInteger()),
            sa.Column("pb_percentile", sa.SmallInteger()),
            sa.Column("dv_percentile", sa.SmallInteger()),
            sa.Column("pe_cross_percentile", sa.SmallInteger()),
            sa.Column("pb_cross_percentile", sa.SmallInteger()),
            sa.Column("amount_share", sa.Numeric(8, 6)),
            sa.Column("amount_share_percentile", sa.SmallInteger()),
            sa.Column("turnover_percentile", sa.SmallInteger()),
            sa.Column("ret20", sa.Numeric(10, 4)),
            sa.Column("ret20_percentile", sa.SmallInteger()),
            sa.Column("sentiment_percentile", sa.SmallInteger()),
            sa.Column("crowding_score", sa.SmallInteger()),
            sa.Column(
                "crowding_level", sa.String(16), nullable=False,
                server_default="样本不足",
            ),
            sa.Column("main_net_inflow", sa.Numeric(24, 2)),
            sa.Column("main_net_inflow_5d", sa.Numeric(24, 2)),
            sa.Column(
                "computed_at", sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
            sa.PrimaryKeyConstraint(
                "trade_date", "sector_code",
                name="pk_fact_sector_valuation_daily",
            ),
        )
    if not _has_index(
        "fact_sector_valuation_daily", "ix_fact_sector_valuation_trade"
    ):
        op.create_index(
            "ix_fact_sector_valuation_trade",
            "fact_sector_valuation_daily",
            ["trade_date"],
        )


def downgrade() -> None:
    if _has_index(
        "fact_sector_valuation_daily", "ix_fact_sector_valuation_trade"
    ):
        op.drop_index(
            "ix_fact_sector_valuation_trade",
            table_name="fact_sector_valuation_daily",
        )
    if _has_table("fact_sector_valuation_daily"):
        op.drop_table("fact_sector_valuation_daily")
