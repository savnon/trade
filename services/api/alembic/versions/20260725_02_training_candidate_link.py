"""M6: link training sessions to candidates

Revision ID: 20260725_02
Revises: 20260725_01
Create Date: 2026-07-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260725_02"
down_revision: Union[str, None] = "20260725_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("training_sessions", sa.Column("source_candidate_id", sa.Integer(), nullable=True))
    op.create_index(
        "ix_training_sessions_source_candidate_id",
        "training_sessions",
        ["source_candidate_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_training_sessions_source_candidate_id", table_name="training_sessions")
    op.drop_column("training_sessions", "source_candidate_id")
