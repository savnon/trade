"""Add comprehensive training sessions.

Revision ID: 20260801_01
Revises: 20260725_07
Create Date: 2026-08-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260801_01"
down_revision: str | None = "20260725_07"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "comprehensive_training_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("current_date", sa.Date(), nullable=False),
        sa.Column("mode", sa.String(length=32), nullable=False),
        sa.Column("status", sa.Enum("active", "finished", "archived", native_enum=False), nullable=False),
        sa.Column("initial_cash", sa.Numeric(18, 4), nullable=False),
        sa.Column("cash", sa.Numeric(18, 4), nullable=False),
        sa.Column("realized_pnl", sa.Numeric(18, 4), nullable=False),
        sa.Column("review_notes", sa.Text(), nullable=False),
        sa.Column("tags_json", sa.Text(), nullable=False),
        sa.Column("discipline_score", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_comprehensive_training_sessions_start_date",
        "comprehensive_training_sessions",
        ["start_date"],
    )
    op.create_index(
        "ix_comprehensive_training_sessions_current_date",
        "comprehensive_training_sessions",
        ["current_date"],
    )

    op.create_table(
        "comprehensive_training_orders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("security_code", sa.String(length=6), nullable=False),
        sa.Column("security_name", sa.String(length=64), nullable=False),
        sa.Column("side", sa.Enum("buy", "sell", native_enum=False), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("price", sa.Numeric(18, 4), nullable=False),
        sa.Column("fee", sa.Numeric(18, 4), nullable=False),
        sa.Column("pnl", sa.Numeric(18, 4), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("plan", sa.Text(), nullable=False),
        sa.Column("risk", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["comprehensive_training_sessions.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_comprehensive_training_orders_session_id",
        "comprehensive_training_orders",
        ["session_id"],
    )
    op.create_index(
        "ix_comprehensive_training_orders_security_code",
        "comprehensive_training_orders",
        ["security_code"],
    )
    op.create_index(
        "ix_comprehensive_training_orders_trade_date",
        "comprehensive_training_orders",
        ["trade_date"],
    )
    op.create_index(
        "ix_comprehensive_orders_session_date",
        "comprehensive_training_orders",
        ["session_id", "trade_date"],
    )

    op.create_table(
        "comprehensive_training_journal_entries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("entry_type", sa.String(length=24), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("tags_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["comprehensive_training_sessions.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_comprehensive_training_journal_entries_session_id",
        "comprehensive_training_journal_entries",
        ["session_id"],
    )
    op.create_index(
        "ix_comprehensive_training_journal_entries_trade_date",
        "comprehensive_training_journal_entries",
        ["trade_date"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_comprehensive_training_journal_entries_trade_date",
        table_name="comprehensive_training_journal_entries",
    )
    op.drop_index(
        "ix_comprehensive_training_journal_entries_session_id",
        table_name="comprehensive_training_journal_entries",
    )
    op.drop_table("comprehensive_training_journal_entries")
    op.drop_index("ix_comprehensive_orders_session_date", table_name="comprehensive_training_orders")
    op.drop_index("ix_comprehensive_training_orders_trade_date", table_name="comprehensive_training_orders")
    op.drop_index("ix_comprehensive_training_orders_security_code", table_name="comprehensive_training_orders")
    op.drop_index("ix_comprehensive_training_orders_session_id", table_name="comprehensive_training_orders")
    op.drop_table("comprehensive_training_orders")
    op.drop_index(
        "ix_comprehensive_training_sessions_current_date",
        table_name="comprehensive_training_sessions",
    )
    op.drop_index(
        "ix_comprehensive_training_sessions_start_date",
        table_name="comprehensive_training_sessions",
    )
    op.drop_table("comprehensive_training_sessions")
