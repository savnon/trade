"""M2-M3: 短线研究对象 + 策略候选 + 采集任务日志

Revision ID: 20260721_02_short_term_models
Revises: 20260721_01_market_facts
Create Date: 2026-07-21
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers
revision: str = "20260721_02"
down_revision: Union[str, None] = "20260721_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # M2: LimitEvent
    op.create_table(
        "limit_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("security_code", sa.String(6), nullable=False, index=True),
        sa.Column("security_name", sa.String(64), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column(
            "event_type",
            sa.Enum(
                "first_board", "second_board", "nth_board",
                "broken_board", "limit_up",
                name="limiteventtype",
            ),
            nullable=False,
        ),
        sa.Column("board_count", sa.Integer(), default=0),
        sa.Column("first_touch_time", sa.String(8), nullable=True),
        sa.Column("last_seal_time", sa.String(8), nullable=True),
        sa.Column("open_count", sa.Integer(), default=0),
        sa.Column("seal_duration_min", sa.Integer(), nullable=True),
        sa.Column("seal_amount", sa.Numeric(24, 4), nullable=True),
        sa.Column("is_tradable", sa.Boolean(), default=True),
        sa.Column("sector_code", sa.String(32), nullable=True),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_limit_events_code_date",
        "limit_events",
        ["security_code", "trade_date"],
        unique=True,
    )

    # M2: Sector
    op.create_table(
        "sectors",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(32), unique=True, index=True),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("sector_type", sa.String(32), default="concept"),
        sa.Column("constituents_json", sa.Text(), nullable=True),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    )

    # M2: SectorSnapshot
    op.create_table(
        "sector_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sector_code", sa.String(32), nullable=False, index=True),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("limit_up_count", sa.Integer(), default=0),
        sa.Column("max_board", sa.Integer(), default=0),
        sa.Column("centerpiece_code", sa.String(6), nullable=True),
        sa.Column(
            "tier",
            sa.Enum(
                "major", "strong_branch", "intraday_pulse", "noise",
                name="sectortier",
            ),
            default="noise",
        ),
        sa.Column("echelon_gap", sa.Boolean(), default=False),
        sa.Column("diffusion_speed", sa.Float(), default=0.0),
        sa.Column("strength_score", sa.Float(), default=0.0),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_sector_snapshots_code_date",
        "sector_snapshots",
        ["sector_code", "trade_date"],
        unique=True,
    )

    # M3: StrategyDefinition
    op.create_table(
        "strategy_definitions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column(
            "strategy_type",
            sa.Enum(
                "first_board", "two_into_three", "dragon_leader",
                name="strategytype",
            ),
            nullable=False,
        ),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("rules_json", sa.Text(), nullable=False),
        sa.Column("risk_vetos_json", sa.Text(), default="[]"),
        sa.Column("weight_json", sa.Text(), default="{}"),
        sa.Column("is_active", sa.Boolean(), default=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    # M3: StrategyRun
    op.create_table(
        "strategy_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "strategy_type",
            sa.Enum(
                "first_board", "two_into_three", "dragon_leader",
                name="strategytype",
            ),
            nullable=False,
        ),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("pending", "running", "success", "failed", name="taskstatus"),
            default="pending",
        ),
        sa.Column("input_snapshot_json", sa.Text(), default="{}"),
        sa.Column("output_candidate_ids", sa.Text(), default="[]"),
        sa.Column("rule_version", sa.String(32), nullable=False),
        sa.Column("code_version", sa.String(32), default="0.1.0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
    )

    # M3: Candidate
    op.create_table(
        "candidates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("strategy_run_id", sa.Integer(), sa.ForeignKey("strategy_runs.id"), index=True),
        sa.Column("security_code", sa.String(6), nullable=False, index=True),
        sa.Column("security_name", sa.String(64), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column(
            "strategy_type",
            sa.Enum(
                "first_board", "two_into_three", "dragon_leader",
                name="strategytype",
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("active", "confirmed", "failed", "archived", name="candidatestatus"),
            default="active",
        ),
        sa.Column("rank", sa.Integer(), default=0),
        sa.Column("inclusion_reason", sa.Text(), default=""),
        sa.Column("elimination_reason", sa.Text(), default=""),
        sa.Column("rule_version", sa.String(32), nullable=False),
        sa.Column("score_json", sa.Text(), default="{}"),
        sa.Column("veto_json", sa.Text(), default="[]"),
        sa.Column("snapshot_json", sa.Text(), default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_candidates_date_strategy",
        "candidates",
        ["trade_date", "strategy_type"],
    )

    # M3: TradePlan
    op.create_table(
        "trade_plans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("candidate_id", sa.Integer(), sa.ForeignKey("candidates.id"), unique=True, index=True),
        sa.Column("confirm_conditions", sa.Text(), default=""),
        sa.Column("invalidation_conditions", sa.Text(), default=""),
        sa.Column("watch_prices_json", sa.Text(), default="[]"),
        sa.Column("risk_notes", sa.Text(), default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    # Ingest task log
    op.create_table(
        "ingest_task_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("task_type", sa.String(64), nullable=False, index=True),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column(
            "status",
            sa.Enum("pending", "running", "success", "failed", name="taskstatus"),
            default="pending",
        ),
        sa.Column("total", sa.Integer(), default=0),
        sa.Column("upserted", sa.Integer(), default=0),
        sa.Column("skipped", sa.Integer(), default=0),
        sa.Column("errors_json", sa.Text(), default="[]"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("ingest_task_logs")
    op.drop_table("trade_plans")
    op.drop_table("candidates")
    op.drop_table("strategy_runs")
    op.drop_table("strategy_definitions")
    op.drop_table("sector_snapshots")
    op.drop_table("sectors")
    op.drop_table("limit_events")
    # Drop enums
    sa_enum_names = ["limiteventtype", "sectortier", "strategytype", "taskstatus", "candidatestatus"]
    for name in sa_enum_names:
        op.execute(f"DROP TYPE IF EXISTS {name}")
