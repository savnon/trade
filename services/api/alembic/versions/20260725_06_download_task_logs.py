"""Add download task logs.

Revision ID: 20260725_06
Revises: 20260725_05
Create Date: 2026-07-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260725_06"
down_revision: str | None = "20260725_05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "data_download_task_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("level", sa.String(length=16), nullable=False),
        sa.Column("item", sa.String(length=128), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False),
        sa.Column("upserted_rows", sa.Integer(), nullable=False),
        sa.Column("skipped_rows", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["task_id"], ["data_download_tasks.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_data_download_task_logs_task_id", "data_download_task_logs", ["task_id"])


def downgrade() -> None:
    op.drop_index("ix_data_download_task_logs_task_id", table_name="data_download_task_logs")
    op.drop_table("data_download_task_logs")
