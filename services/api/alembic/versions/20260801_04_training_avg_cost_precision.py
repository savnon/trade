"""Increase training average cost precision.

Revision ID: 20260801_04
Revises: 20260801_03
Create Date: 2026-08-01
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260801_04"
down_revision: str | None = "20260801_03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("training_sessions") as batch_op:
        batch_op.alter_column(
            "avg_cost",
            existing_type=sa.Numeric(18, 4),
            type_=sa.Numeric(18, 8),
            existing_nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("training_sessions") as batch_op:
        batch_op.alter_column(
            "avg_cost",
            existing_type=sa.Numeric(18, 8),
            type_=sa.Numeric(18, 4),
            existing_nullable=False,
        )
