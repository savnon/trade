"""Add quant factor and backtest tables.

Revision ID: 20260801_03
Revises: 20260801_02
Create Date: 2026-08-01
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260801_03"
down_revision: str | None = "20260801_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "factor_definitions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("direction", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_factor_definitions_code", "factor_definitions", ["code"], unique=True)

    op.create_table(
        "factor_values",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("factor_code", sa.String(length=64), nullable=False),
        sa.Column("security_code", sa.String(length=6), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("percentile", sa.Float(), nullable=True),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_factor_values_code_date", "factor_values", ["factor_code", "trade_date"])
    op.create_index(
        "ix_factor_values_factor_security_date",
        "factor_values",
        ["factor_code", "security_code", "trade_date"],
        unique=True,
    )
    op.create_index("ix_factor_values_factor_code", "factor_values", ["factor_code"])
    op.create_index("ix_factor_values_security_code", "factor_values", ["security_code"])
    op.create_index("ix_factor_values_trade_date", "factor_values", ["trade_date"])

    op.create_table(
        "quant_strategies",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("universe", sa.String(length=32), nullable=False),
        sa.Column("config_json", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "quant_backtest_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("strategy_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("initial_cash", sa.Numeric(18, 4), nullable=False),
        sa.Column("config_json", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("pending", "running", "success", "failed", native_enum=False),
            nullable=False,
        ),
        sa.Column("total_return", sa.Float(), nullable=False),
        sa.Column("annual_return", sa.Float(), nullable=False),
        sa.Column("max_drawdown", sa.Float(), nullable=False),
        sa.Column("sharpe", sa.Float(), nullable=False),
        sa.Column("win_rate", sa.Float(), nullable=False),
        sa.Column("turnover", sa.Float(), nullable=False),
        sa.Column("trade_count", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["strategy_id"], ["quant_strategies.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_quant_backtest_runs_strategy_id", "quant_backtest_runs", ["strategy_id"])
    op.create_index("ix_quant_backtest_runs_start_date", "quant_backtest_runs", ["start_date"])
    op.create_index("ix_quant_backtest_runs_end_date", "quant_backtest_runs", ["end_date"])

    op.create_table(
        "quant_backtest_trades",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("security_code", sa.String(length=6), nullable=False),
        sa.Column("security_name", sa.String(length=64), nullable=False),
        sa.Column("side", sa.Enum("buy", "sell", native_enum=False), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("price", sa.Numeric(18, 4), nullable=False),
        sa.Column("fee", sa.Numeric(18, 4), nullable=False),
        sa.Column("tax", sa.Numeric(18, 4), nullable=False),
        sa.Column("pnl", sa.Numeric(18, 4), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("holding_days", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["quant_backtest_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_quant_backtest_trades_run_id", "quant_backtest_trades", ["run_id"])
    op.create_index("ix_quant_backtest_trades_trade_date", "quant_backtest_trades", ["trade_date"])
    op.create_index(
        "ix_quant_backtest_trades_security_code",
        "quant_backtest_trades",
        ["security_code"],
    )
    op.create_index(
        "ix_quant_backtest_trades_run_date",
        "quant_backtest_trades",
        ["run_id", "trade_date"],
    )

    op.create_table(
        "quant_backtest_equity_points",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("cash", sa.Numeric(18, 4), nullable=False),
        sa.Column("market_value", sa.Numeric(18, 4), nullable=False),
        sa.Column("equity", sa.Numeric(18, 4), nullable=False),
        sa.Column("drawdown", sa.Float(), nullable=False),
        sa.Column("position_count", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["quant_backtest_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_quant_backtest_equity_points_run_date",
        "quant_backtest_equity_points",
        ["run_id", "trade_date"],
        unique=True,
    )
    op.create_index(
        "ix_quant_backtest_equity_points_run_id",
        "quant_backtest_equity_points",
        ["run_id"],
    )
    op.create_index(
        "ix_quant_backtest_equity_points_trade_date",
        "quant_backtest_equity_points",
        ["trade_date"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_quant_backtest_equity_points_trade_date",
        table_name="quant_backtest_equity_points",
    )
    op.drop_index(
        "ix_quant_backtest_equity_points_run_id",
        table_name="quant_backtest_equity_points",
    )
    op.drop_index(
        "ix_quant_backtest_equity_points_run_date",
        table_name="quant_backtest_equity_points",
    )
    op.drop_table("quant_backtest_equity_points")
    op.drop_index("ix_quant_backtest_trades_run_date", table_name="quant_backtest_trades")
    op.drop_index("ix_quant_backtest_trades_security_code", table_name="quant_backtest_trades")
    op.drop_index("ix_quant_backtest_trades_trade_date", table_name="quant_backtest_trades")
    op.drop_index("ix_quant_backtest_trades_run_id", table_name="quant_backtest_trades")
    op.drop_table("quant_backtest_trades")
    op.drop_index("ix_quant_backtest_runs_end_date", table_name="quant_backtest_runs")
    op.drop_index("ix_quant_backtest_runs_start_date", table_name="quant_backtest_runs")
    op.drop_index("ix_quant_backtest_runs_strategy_id", table_name="quant_backtest_runs")
    op.drop_table("quant_backtest_runs")
    op.drop_table("quant_strategies")
    op.drop_index("ix_factor_values_trade_date", table_name="factor_values")
    op.drop_index("ix_factor_values_security_code", table_name="factor_values")
    op.drop_index("ix_factor_values_factor_code", table_name="factor_values")
    op.drop_index("ix_factor_values_factor_security_date", table_name="factor_values")
    op.drop_index("ix_factor_values_code_date", table_name="factor_values")
    op.drop_table("factor_values")
    op.drop_index("ix_factor_definitions_code", table_name="factor_definitions")
    op.drop_table("factor_definitions")
