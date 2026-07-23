"""M5: 表现回写与统计 — 单元测试 + API集成测试。"""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    Bar,
    Candidate,
    CandidateStatus,
    Exchange,
    Security,
    StrategyType,
)
from trade_workbench.services.outcome_stats import OutcomeService, StatisticsService

_UTC = UTC
_TRADE_DATE = date(2026, 7, 21)


# ── Helpers ──


def _seed_candidate_with_bars(
    session: Session,
    code: str = "600519",
    name: str = "贵州茅台",
    trade_date: date = _TRADE_DATE,
    close_val: float = 1000.0,
    bar_dates: list[tuple[int, float, float, float]] | None = None,
) -> Candidate:
    """创建 Security + Bar + Candidate 的完整种子。"""
    now = datetime(2026, 7, 21, 9, 0, tzinfo=_UTC)
    s = Security(
        code=code,
        name=name,
        exchange=Exchange.SHANGHAI,
        board="main",
        source="test",
        observed_at=now,
        created_at=now,
    )
    session.add(s)
    session.flush()

    # Default: base day bar
    session.add(
        Bar(
            security_id=s.id,
            period="daily",
            observed_at=datetime.combine(trade_date, datetime.min.time(), tzinfo=_UTC),
            open=Decimal(close_val * 0.99),
            high=Decimal(close_val * 1.05),
            low=Decimal(close_val * 0.97),
            close=Decimal(close_val),
            volume=1_000_000,
            amount=Decimal(close_val * 1_000_000),
            source="test",
        )
    )

    # Extra bars for T+N dates
    if bar_dates:
        for offset, o, h, c in bar_dates:
            target_date = trade_date + __import__("datetime").timedelta(days=offset)
            session.add(
                Bar(
                    security_id=s.id,
                    period="daily",
                    observed_at=datetime.combine(target_date, datetime.min.time(), tzinfo=_UTC),
                    open=Decimal(o),
                    high=Decimal(h),
                    low=Decimal(o),
                    close=Decimal(c),
                    volume=500_000,
                    amount=Decimal(c * 500_000),
                    source="test",
                )
            )

    c = Candidate(
        security_code=code,
        security_name=name,
        trade_date=trade_date,
        strategy_type=StrategyType.FIRST_BOARD,
        strategy_run_id=1,
        status=CandidateStatus.ACTIVE,
        rank=1,
        score_json='{"total": 85.0}',
        inclusion_reason="首板+板块共振",
        rule_version="v1.0",
        created_at=now,
    )
    session.add(c)
    session.commit()
    return c


# ── Unit Tests ──


class TestOutcomeService:
    def test_writeback_t1_t3_t5(self, db_session: Session) -> None:
        """T+1/-1/+1 表现、T+3/+2/+3 表现、T+5/+3/+5 表现。"""
        c = _seed_candidate_with_bars(
            db_session,
            close_val=1000.0,
            bar_dates=[
                (1, 1010, 1020, 990),   # T+1: -1.0% close
                (3, 1020, 1030, 1020),   # T+3: +2.0% close
                (5, 1030, 1040, 1030),   # T+5: +3.0% close
            ],
        )

        check = date(2026, 7, 26)  # allows T+1/T+3/T+5 to all be readable
        service = OutcomeService(db_session)
        outcomes = service.writeback(c.id, check)

        assert len(outcomes) == 3
        labels = {o.t_label for o in outcomes}
        assert labels == {"T+1", "T+3", "T+5"}

    def test_writeback_partial_t(self, db_session: Session) -> None:
        """只有 T+1 和 T+3 到达的情况。"""
        c = _seed_candidate_with_bars(
            db_session,
            close_val=1000.0,
            bar_dates=[
                (1, 1010, 1020, 990),
                (3, 1020, 1030, 1020),
            ],
        )

        check = date(2026, 7, 24)  # only T+1 and T+3
        service = OutcomeService(db_session)
        outcomes = service.writeback(c.id, check)

        labels = {o.t_label for o in outcomes}
        assert labels == {"T+1", "T+3"}

    def test_writeback_candidate_not_found(self, db_session: Session) -> None:
        service = OutcomeService(db_session)
        outcomes = service.writeback(99999, _TRADE_DATE)
        assert outcomes == []

    def test_returns_correct(self, db_session: Session) -> None:
        """验证收益率计算：T+1 收盘 990 => -1.0%"""
        c = _seed_candidate_with_bars(
            db_session,
            close_val=1000.0,
            bar_dates=[(1, 1010, 1020, 990)],
        )

        check = date(2026, 7, 22)
        service = OutcomeService(db_session)
        outcomes = service.writeback(c.id, check)

        t1 = next(o for o in outcomes if o.t_label == "T+1")
        assert t1.close_return == Decimal("-1.0000")

    def test_list_by_candidate(self, db_session: Session) -> None:
        c = _seed_candidate_with_bars(
            db_session,
            close_val=1000.0,
            bar_dates=[(1, 1010, 1020, 990)],
        )
        check = date(2026, 7, 22)
        service = OutcomeService(db_session)
        service.writeback(c.id, check)

        outcomes = service.list_by_candidate(c.id)
        assert len(outcomes) == 1
        assert outcomes[0].t_label == "T+1"


class TestStatisticsService:
    def test_compute_stats_basic(self, db_session: Session) -> None:
        # Seed candidate + outcome
        c = _seed_candidate_with_bars(
            db_session,
            close_val=1000.0,
            bar_dates=[(1, 1010, 1020, 1020)],  # T+1: +2.0%
        )
        check = date(2026, 7, 22)
        OutcomeService(db_session).writeback(c.id, check)

        stats = StatisticsService(db_session).compute_stats()
        assert len(stats) == 1
        assert stats[0]["strategy_type"] == "first_board"
        assert stats[0]["sample_size"] == 1
        assert stats[0]["win_rate"] == 1.0  # +2.0% is a win

    def test_compute_stats_multiple(self, db_session: Session) -> None:
        # Win (T+1 close=1020, +2.0%)
        c1 = _seed_candidate_with_bars(
            db_session,
            code="600519",
            name="茅台",
            close_val=1000.0,
            bar_dates=[(1, 1010, 1020, 1020)],
        )
        check1 = date(2026, 7, 22)
        OutcomeService(db_session).writeback(c1.id, check1)

        # Loss (T+1 close=970, -3.0%)
        c2 = _seed_candidate_with_bars(
            db_session,
            code="000858",
            name="五粮液",
            close_val=1000.0,
            bar_dates=[(1, 990, 1000, 970)],
        )
        check2 = date(2026, 7, 22)
        OutcomeService(db_session).writeback(c2.id, check2)

        # Win (T+1 close=1050, +5.0%)
        c3 = _seed_candidate_with_bars(
            db_session,
            code="300750",
            name="宁德时代",
            close_val=1000.0,
            bar_dates=[(1, 1030, 1050, 1050)],
        )
        check3 = date(2026, 7, 22)
        OutcomeService(db_session).writeback(c3.id, check3)

        stats = StatisticsService(db_session).compute_stats()
        assert len(stats) == 1
        s = stats[0]
        # 2 wins, 1 loss
        assert s["sample_size"] == 3
        assert round(s["win_rate"], 2) == 0.67  # 2/3

    def test_max_drawdown_calculation(self) -> None:
        """直接测 _max_drawdown 静态方法。"""
        returns = [5.0, -2.0, -1.0, 3.0, -4.0]
        dd = StatisticsService._max_drawdown(returns)
        # cumulative: 5, 3, 2, 5, 1 => max dd = 5-1 = 4
        assert dd == 4.0

    def test_empty_stats(self, db_session: Session) -> None:
        stats = StatisticsService(db_session).compute_stats()
        assert stats == []


# ── API Integration Tests ──


@pytest.fixture
def api_seed(db_session: Session) -> None:
    """API 集成种子。"""
    from trade_workbench.domain.models import (
        Bar,
        LimitEvent,
        LimitEventType,
        MarketEmotion,
        MarketSnapshot,
    )
    observed = datetime(2026, 7, 21, 15, 0, tzinfo=_UTC)
    s = Security(code="600001", name="测试龙头", exchange="SSE", board="main",
                 status="active", source="test",
                 observed_at=observed, created_at=observed)
    db_session.add(s)
    db_session.flush()

    db_session.add_all([
        Bar(security_id=s.id, period="daily",
            observed_at=datetime(2026, 7, 20, tzinfo=_UTC),
            open=950, high=1020, low=940, close=1000,
            volume=1000000, amount=1000000000, source="test"),
        Bar(security_id=s.id, period="daily",
            observed_at=datetime(2026, 7, 21, tzinfo=_UTC),
            open=1050, high=1100, low=1050, close=1100,
            volume=500000, amount=550000000, source="test"),
    ])

    db_session.add(MarketSnapshot(
        trade_date=_TRADE_DATE, limit_up_count=42, limit_down_count=8,
        broken_board_count=19, max_streak=5,
        emotion=MarketEmotion.REPAIR, source="test", observed_at=observed,
    ))

    db_session.add(LimitEvent(
        security_code="600001", security_name="测试龙头",
        trade_date=_TRADE_DATE, event_type=LimitEventType.FIRST_BOARD,
        board_count=1, source="detector", observed_at=observed,
    ))
    db_session.commit()


class TestAnalyticsAPI:
    def test_writeback_outcomes_api(self, client: TestClient, api_seed: None) -> None:
        """通过 API 触发回写。"""
        # First create a candidate
        resp = client.post("/api/v1/strategy-runs", json={
            "strategy_type": "first_board",
            "trade_date": str(_TRADE_DATE),
        })
        assert resp.status_code == 200

        candidates = client.get(f"/api/v1/candidates/{_TRADE_DATE}").json()
        if not candidates:
            pytest.skip("No candidates created")
        candidate_id = candidates[0]["id"]

        resp = client.post("/api/v1/outcomes/writeback", json={
            "candidate_id": candidate_id,
            "check_date": str(_TRADE_DATE),
        })
        assert resp.status_code == 200
        # May return empty if no bars exist for T+N dates

    def test_list_outcomes_api(self, client: TestClient, api_seed: None) -> None:
        # Create candidate
        resp = client.post("/api/v1/strategy-runs", json={
            "strategy_type": "first_board",
            "trade_date": str(_TRADE_DATE),
        })
        assert resp.status_code == 200

        candidates = client.get(f"/api/v1/candidates/{_TRADE_DATE}").json()
        if not candidates:
            pytest.skip("No candidates created")
        candidate_id = candidates[0]["id"]

        resp = client.get(f"/api/v1/outcomes/{candidate_id}")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_strategy_stats_api(self, client: TestClient, api_seed: None) -> None:
        resp = client.get("/api/v1/analytics/strategies")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_strategy_stats_with_filter(self, client: TestClient, api_seed: None) -> None:
        resp = client.get(
            "/api/v1/analytics/strategies"
            "?strategy_type=first_board"
            "&start_date=2026-01-01"
            "&end_date=2026-12-31"
        )
        assert resp.status_code == 200
