"""M4-M5: 信息证据 + AI研究 + 表现回写

Revision ID: 20260721_03
Revises: 20260721_02
Create Date: 2026-07-21
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers
revision: str = "20260721_03"
down_revision: Union[str, None] = "20260721_02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # M4: Source
    op.create_table(
        "sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False, unique=True),
        sa.Column(
            "level",
            sa.Enum("official", "authorized", "research", "aggregator", name="sourcelevel"),
            nullable=False,
            server_default="aggregator",
        ),
        sa.Column("credibility", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("license_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    # M4: NewsEvent (self-referencing FK inline)
    op.create_table(
        "news_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("url", sa.String(1024), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scraped_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_name", sa.String(128), nullable=False),
        sa.Column(
            "source_level",
            sa.Enum("official", "authorized", "research", "aggregator", name="sourcelevel"),
            nullable=False,
            server_default="aggregator",
        ),
        sa.Column(
            "event_type",
            sa.Enum(
                "policy", "order", "earnings", "ma", "buyback",
                "reduction", "regulation", "clarification", "other",
                name="newseventtype",
            ),
            nullable=False,
            server_default="other",
        ),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("related_codes_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("is_duplicate", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("duplicate_of_id", sa.Integer(), sa.ForeignKey("news_events.id"), nullable=True),
        sa.Column("entities_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_news_events_published", "news_events", ["published_at"])
    op.create_index("ix_news_events_type", "news_events", ["event_type"])

    # M4: Evidence
    op.create_table(
        "evidence",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("candidate_id", sa.Integer(), sa.ForeignKey("candidates.id"), nullable=False),
        sa.Column("news_event_id", sa.Integer(), sa.ForeignKey("news_events.id"), nullable=True),
        sa.Column("stance", sa.String(16), nullable=False),
        sa.Column("fact", sa.Text(), nullable=False),
        sa.Column("source_name", sa.String(128), nullable=False),
        sa.Column(
            "source_level",
            sa.Enum("official", "authorized", "research", "aggregator", name="sourcelevel"),
            nullable=False,
            server_default="aggregator",
        ),
        sa.Column("cited_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_evidence_candidate", "evidence", ["candidate_id"])

    # M4: AIAnalysis
    op.create_table(
        "ai_analyses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("candidate_id", sa.Integer(), sa.ForeignKey("candidates.id"), nullable=False),
        sa.Column("model_version", sa.String(64), nullable=False),
        sa.Column("prompt_version", sa.String(32), nullable=False),
        sa.Column("evidence_ids_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("support_reasons", sa.Text(), nullable=False, server_default=""),
        sa.Column("counter_risks", sa.Text(), nullable=False, server_default=""),
        sa.Column("unknowns", sa.Text(), nullable=False, server_default=""),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("fallback_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ai_analyses_candidate", "ai_analyses", ["candidate_id"])

    # M5: Outcome
    op.create_table(
        "outcomes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("candidate_id", sa.Integer(), sa.ForeignKey("candidates.id"), nullable=False),
        sa.Column("check_date", sa.Date(), nullable=False),
        sa.Column("t_label", sa.String(8), nullable=False),
        sa.Column("open_return", sa.Numeric(10, 4), nullable=True),
        sa.Column("high_return", sa.Numeric(10, 4), nullable=True),
        sa.Column("close_return", sa.Numeric(10, 4), nullable=True),
        sa.Column("is_tradable", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_outcomes_candidate_check", "outcomes", ["candidate_id", "t_label"], unique=True,
    )


def downgrade() -> None:
    op.drop_table("outcomes")
    op.drop_table("ai_analyses")
    op.drop_table("evidence")
    op.drop_table("news_events")
    op.drop_table("sources")
    op.execute("DROP TYPE IF EXISTS sourcelevel")
    op.execute("DROP TYPE IF EXISTS newseventtype")
