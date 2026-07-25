"""M6: training workbench

Revision ID: 20260725_01
Revises: 20260721_03
Create Date: 2026-07-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260725_01"
down_revision: Union[str, None] = "20260721_03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "training_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("security_code", sa.String(6), nullable=False),
        sa.Column("security_name", sa.String(64), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column(
            "mode",
            sa.Enum("replay", "blind", "live_paper", name="trainingmode"),
            nullable=False,
            server_default="replay",
        ),
        sa.Column(
            "status",
            sa.Enum("active", "finished", "archived", name="trainingstatus"),
            nullable=False,
            server_default="active",
        ),
        sa.Column("initial_cash", sa.Numeric(18, 4), nullable=False),
        sa.Column("cash", sa.Numeric(18, 4), nullable=False),
        sa.Column("position_qty", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("avg_cost", sa.Numeric(18, 4), nullable=False, server_default="0"),
        sa.Column("realized_pnl", sa.Numeric(18, 4), nullable=False, server_default="0"),
        sa.Column("current_bar_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("review_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("tags_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("discipline_score", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_training_sessions_code_date",
        "training_sessions",
        ["security_code", "trade_date"],
    )
    op.create_index("ix_training_sessions_security_code", "training_sessions", ["security_code"])

    op.create_table(
        "paper_orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_id", sa.Integer(), sa.ForeignKey("training_sessions.id"), nullable=False),
        sa.Column(
            "side",
            sa.Enum("buy", "sell", name="paperorderside"),
            nullable=False,
        ),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column(
            "order_type",
            sa.Enum("market", "limit", name="paperordertype"),
            nullable=False,
            server_default="market",
        ),
        sa.Column("limit_price", sa.Numeric(18, 4), nullable=True),
        sa.Column(
            "status",
            sa.Enum("filled", "rejected", name="paperorderstatus"),
            nullable=False,
            server_default="filled",
        ),
        sa.Column("bar_index", sa.Integer(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("rejection_reason", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_paper_orders_session_id", "paper_orders", ["session_id"])

    op.create_table(
        "paper_fills",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_id", sa.Integer(), sa.ForeignKey("training_sessions.id"), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("paper_orders.id"), nullable=False),
        sa.Column(
            "side",
            sa.Enum("buy", "sell", name="paperorderside"),
            nullable=False,
        ),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("price", sa.Numeric(18, 4), nullable=False),
        sa.Column("fee", sa.Numeric(18, 4), nullable=False, server_default="0"),
        sa.Column("pnl", sa.Numeric(18, 4), nullable=False, server_default="0"),
        sa.Column("filled_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_paper_fills_session_id", "paper_fills", ["session_id"])
    op.create_index("ix_paper_fills_order_id", "paper_fills", ["order_id"])

    op.create_table(
        "training_journal_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_id", sa.Integer(), sa.ForeignKey("training_sessions.id"), nullable=False),
        sa.Column("bar_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("entry_type", sa.String(24), nullable=False, server_default="review"),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("tags_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_training_journal_entries_session_id",
        "training_journal_entries",
        ["session_id"],
    )


def downgrade() -> None:
    op.drop_table("training_journal_entries")
    op.drop_table("paper_fills")
    op.drop_table("paper_orders")
    op.drop_table("training_sessions")
    op.execute("DROP TYPE IF EXISTS trainingmode")
    op.execute("DROP TYPE IF EXISTS trainingstatus")
    op.execute("DROP TYPE IF EXISTS paperorderside")
    op.execute("DROP TYPE IF EXISTS paperordertype")
    op.execute("DROP TYPE IF EXISTS paperorderstatus")
