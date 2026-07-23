"""M3 策略引擎测试 — 首板/二进三/龙头观察。"""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    Bar,
    LimitEvent,
    LimitEventType,
    MarketEmotion,
    MarketSnapshot,
    Security,
    StrategyType,
    TaskStatus,
)
from trade_workbench.services.strategy_engine import StrategyEngine

_UTC = UTC
_TRADE_DATE = date(2026, 7, 21)


@pytest.fixture
def engine_ctx(db_session: Session) -> None:
    """准备好策略引擎运行所需的种子数据。"""
    observed = datetime(2026, 7, 21, 15, 0, tzinfo=_UTC)
    s1 = Security(code="600001", name="龙头A", exchange="SSE", board="main",
                  status="active", source="test", observed_at=observed, created_at=observed)
    s2 = Security(code="000002", name="ST测试", exchange="SZSE", board="main",
                  status="active", is_risk_warning=True,
                  source="test", observed_at=observed, created_at=observed)
    db_session.add_all([s1, s2])
    db_session.add(MarketSnapshot(
        trade_date=_TRADE_DATE,
        limit_up_count=42, limit_down_count=8, broken_board_count=19,
        max_streak=5, emotion=MarketEmotion.REPAIR,
        source="test", observed_at=observed,
    ))
    db_session.commit()
    db_session.add_all([
        Bar(security_id=s1.id, period="daily",
            observed_at=datetime(2026, 7, 20, tzinfo=_UTC),
            open=950, high=1020, low=940, close=1000,
            volume=1000000, amount=1000000000, source="test"),
        Bar(security_id=s1.id, period="daily",
            observed_at=datetime(2026, 7, 21, tzinfo=_UTC),
            open=1050, high=1100, low=1050, close=1100,
            volume=500000, amount=550000000, source="test"),
    ])
    db_session.commit()


class TestStrategyEngine:
    def test_run_first_board_no_events(self, db_session: Session) -> None:
        engine = StrategyEngine(db_session)
        result = engine.run(StrategyType.FIRST_BOARD, _TRADE_DATE)
        assert result.run.status == TaskStatus.SUCCESS
        assert len(result.candidates) == 0

    def test_run_with_limit_events(
        self, db_session: Session, engine_ctx: None
    ) -> None:
        # 添加涨停事件
        db_session.add(LimitEvent(
            security_code="600001", security_name="龙头A",
            trade_date=_TRADE_DATE,
            event_type=LimitEventType.FIRST_BOARD,
            board_count=1, sector_code="BK001",
            source="detector", observed_at=datetime.now(_UTC),
        ))
        db_session.commit()

        engine = StrategyEngine(db_session)
        result = engine.run(StrategyType.FIRST_BOARD, _TRADE_DATE)
        assert result.run.status == TaskStatus.SUCCESS
        assert len(result.candidates) >= 1
        assert result.candidates[0].security_code == "600001"
        assert result.candidates[0].rank == 1
        assert len(result.plans) >= 1

    def test_run_two_into_three(
        self, db_session: Session, engine_ctx: None
    ) -> None:
        db_session.add(LimitEvent(
            security_code="600001", security_name="龙头A",
            trade_date=_TRADE_DATE,
            event_type=LimitEventType.SECOND_BOARD,
            board_count=2, sector_code="BK001",
            source="detector", observed_at=datetime.now(_UTC),
        ))
        db_session.commit()

        engine = StrategyEngine(db_session)
        result = engine.run(StrategyType.TWO_INTO_THREE, _TRADE_DATE)
        assert result.run.status == TaskStatus.SUCCESS
        assert len(result.candidates) >= 1

    def test_run_dragon_leader(
        self, db_session: Session, engine_ctx: None
    ) -> None:
        db_session.add(LimitEvent(
            security_code="600001", security_name="龙头A",
            trade_date=_TRADE_DATE,
            event_type=LimitEventType.NTH_BOARD,
            board_count=3, sector_code="BK001",
            source="detector", observed_at=datetime.now(_UTC),
        ))
        db_session.commit()

        engine = StrategyEngine(db_session)
        result = engine.run(StrategyType.DRAGON_LEADER, _TRADE_DATE)
        assert result.run.status == TaskStatus.SUCCESS
        assert len(result.candidates) >= 1

    def test_veto_st_stocks(
        self, db_session: Session, engine_ctx: None
    ) -> None:
        """验证 ST 股被风险否决排除。"""
        db_session.add(LimitEvent(
            security_code="000002", security_name="ST测试",
            trade_date=_TRADE_DATE,
            event_type=LimitEventType.FIRST_BOARD,
            board_count=1, source="detector", observed_at=datetime.now(_UTC),
        ))
        db_session.commit()

        engine = StrategyEngine(db_session)
        result = engine.run(StrategyType.FIRST_BOARD, _TRADE_DATE)
        # ST 股不应出现在候选里
        st_candidates = [c for c in result.candidates if c.security_code == "000002"]
        assert len(st_candidates) == 0

    def test_create_strategy_run_record(
        self, db_session: Session, engine_ctx: None
    ) -> None:
        db_session.add(LimitEvent(
            security_code="600001", security_name="龙头A",
            trade_date=_TRADE_DATE,
            event_type=LimitEventType.FIRST_BOARD,
            board_count=1, source="detector", observed_at=datetime.now(_UTC),
        ))
        db_session.commit()

        engine = StrategyEngine(db_session)
        result = engine.run(StrategyType.FIRST_BOARD, _TRADE_DATE)
        assert result.run.id is not None
        assert result.run.strategy_type == StrategyType.FIRST_BOARD
        assert result.run.trade_date == _TRADE_DATE
