"""M7: data download tasks

Revision ID: 20260725_03
Revises: 20260725_02
Create Date: 2026-07-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260725_03"
down_revision: Union[str, None] = "20260725_02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "data_download_tasks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("provider_name", sa.String(64), nullable=False, server_default="akshare"),
        sa.Column(
            "data_kind",
            sa.Enum("securities", "calendar", "bars", "snapshots", "all", name="downloaddatakind"),
            nullable=False,
            server_default="all",
        ),
        sa.Column("period", sa.String(16), nullable=False, server_default="daily"),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("incremental", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("resume_enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("force_refresh", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "status",
            sa.Enum(
                "pending", "running", "paused", "success", "failed", "cancelled",
                name="downloadtaskstatus",
            ),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("total_items", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed_items", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("upserted_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_items", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("current_item", sa.String(64), nullable=True),
        sa.Column("checkpoint_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("errors_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("options_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("data_download_tasks")
    op.execute("DROP TYPE IF EXISTS downloaddatakind")
    op.execute("DROP TYPE IF EXISTS downloadtaskstatus")
