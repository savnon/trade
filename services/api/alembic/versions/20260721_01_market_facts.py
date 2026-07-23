"""create initial market fact tables

Revision ID: 20260721_01
Revises:
Create Date: 2026-07-21
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260721_01"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

exchange = sa.Enum("SHANGHAI", "SHENZHEN", name="exchange", native_enum=False)
security_status = sa.Enum(
    "ACTIVE", "SUSPENDED", "DELISTED", name="securitystatus", native_enum=False
)
market_emotion = sa.Enum(
    "ICE",
    "REPAIR",
    "ADVANCE",
    "CLIMAX",
    "HIGH_VOLATILITY",
    "RETREAT",
    "UNKNOWN",
    name="marketemotion",
    native_enum=False,
)


def upgrade() -> None:
    op.create_table(
        "securities",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=6), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("exchange", exchange, nullable=False),
        sa.Column("board", sa.String(length=32), nullable=False),
        sa.Column("status", security_status, nullable=False),
        sa.Column("listed_on", sa.Date(), nullable=True),
        sa.Column("is_risk_warning", sa.Boolean(), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_securities_code", "securities", ["code"], unique=True)

    op.create_table(
        "trading_calendar",
        sa.Column("trade_date", sa.Date(), primary_key=True),
        sa.Column("exchange", exchange, primary_key=True),
        sa.Column("is_open", sa.Boolean(), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "market_snapshots",
        sa.Column("trade_date", sa.Date(), primary_key=True),
        sa.Column("limit_up_count", sa.Integer(), nullable=False),
        sa.Column("limit_down_count", sa.Integer(), nullable=False),
        sa.Column("broken_board_count", sa.Integer(), nullable=False),
        sa.Column("max_streak", sa.Integer(), nullable=False),
        sa.Column("emotion", market_emotion, nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "bars",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("security_id", sa.Integer(), sa.ForeignKey("securities.id"), nullable=False),
        sa.Column("period", sa.String(length=16), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("open", sa.Numeric(18, 4), nullable=False),
        sa.Column("high", sa.Numeric(18, 4), nullable=False),
        sa.Column("low", sa.Numeric(18, 4), nullable=False),
        sa.Column("close", sa.Numeric(18, 4), nullable=False),
        sa.Column("volume", sa.Numeric(24, 4), nullable=False),
        sa.Column("amount", sa.Numeric(24, 4), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
    )
    op.create_index("ix_bars_security_id", "bars", ["security_id"])
    op.create_index(
        "ix_bars_security_period_time",
        "bars",
        ["security_id", "period", "observed_at"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_bars_security_period_time", table_name="bars")
    op.drop_index("ix_bars_security_id", table_name="bars")
    op.drop_table("bars")
    op.drop_table("market_snapshots")
    op.drop_table("trading_calendar")
    op.drop_index("ix_securities_code", table_name="securities")
    op.drop_table("securities")
