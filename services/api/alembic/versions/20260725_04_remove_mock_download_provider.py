"""Remove mock download provider from persisted task defaults.

Revision ID: 20260725_04
Revises: 20260725_03
Create Date: 2026-07-25
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20260725_04"
down_revision: str | None = "20260725_03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "UPDATE data_download_tasks SET provider_name = 'akshare' WHERE provider_name = 'mock'"
    )


def downgrade() -> None:
    pass
