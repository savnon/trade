"""Add real sector field and widen sector code columns.

Revision ID: 20260725_05
Revises: 20260725_04
Create Date: 2026-07-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260725_05"
down_revision: str | None = "20260725_04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("securities") as batch_op:
        batch_op.add_column(sa.Column("sector", sa.String(length=64), nullable=True))
        batch_op.create_index("ix_securities_sector", ["sector"])

    with op.batch_alter_table("limit_events") as batch_op:
        batch_op.alter_column("sector_code", existing_type=sa.String(length=32), type_=sa.String(length=64))

    with op.batch_alter_table("sectors") as batch_op:
        batch_op.alter_column("code", existing_type=sa.String(length=32), type_=sa.String(length=64))

    with op.batch_alter_table("sector_snapshots") as batch_op:
        batch_op.alter_column("sector_code", existing_type=sa.String(length=32), type_=sa.String(length=64))


def downgrade() -> None:
    with op.batch_alter_table("sector_snapshots") as batch_op:
        batch_op.alter_column("sector_code", existing_type=sa.String(length=64), type_=sa.String(length=32))

    with op.batch_alter_table("sectors") as batch_op:
        batch_op.alter_column("code", existing_type=sa.String(length=64), type_=sa.String(length=32))

    with op.batch_alter_table("limit_events") as batch_op:
        batch_op.alter_column("sector_code", existing_type=sa.String(length=64), type_=sa.String(length=32))

    with op.batch_alter_table("securities") as batch_op:
        batch_op.drop_index("ix_securities_sector")
        batch_op.drop_column("sector")
