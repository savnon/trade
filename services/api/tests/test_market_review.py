"""M2 市场复盘服务测试 — LimitDetector, SentimentCalculator, SectorAnalyzer。"""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    Bar,
    LimitEvent,
    LimitEventType,
    MarketEmotion,
    Security,
)
from trade_workbench.services.market_review import (
    LimitDetector,
    SectorAnalyzer,
    SentimentCalculator,
)

_UTC = UTC
_TRADE_DATE = date(2026, 7, 21)
_PREV_DATE = date(2026, 7, 20)


@pytest.fixture
def security_fixture(db_session: Session) -> Security:
    sec = Security(
        code="600000",
        name="测试股份",
        exchange="SSE",
        board="main",
        status="active",
        source="test",
        observed_at=datetime.now(_UTC),
        created_at=datetime.now(_UTC),
    )
    db_session.add(sec)
    db_session.commit()
    return sec


@pytest.fixture
def bars_fixture(db_session: Session, security_fixture: Security) -> None:
    sid = security_fixture.id
    db_session.add_all([
        Bar(
            security_id=sid, period="daily",
            observed_at=datetime(2026, 7, 20, tzinfo=_UTC),
            open=950, high=1020, low=940, close=1000,
            volume=1000000, amount=1000000000, source="test",
        ),
        Bar(
            security_id=sid, period="daily",
            observed_at=datetime(2026, 7, 21, tzinfo=_UTC),
            open=1050, high=1100, low=1050, close=1100,  # +10% 涨停
            volume=500000, amount=550000000, source="test",
        ),
    ])
    db_session.commit()


class TestSentimentCalculator:
    def test_ice(self) -> None:
        calc = SentimentCalculator()
        emotion, ind = calc.calculate(limit_up=10, limit_down=5, broken=3, max_streak=2)
        assert emotion == MarketEmotion.ICE

    def test_advance(self) -> None:
        calc = SentimentCalculator()
        emotion, ind = calc.calculate(limit_up=60, limit_down=10, broken=10, max_streak=5)
        assert emotion == MarketEmotion.ADVANCE

    def test_strong_breadth_is_advance(self) -> None:
        calc = SentimentCalculator()
        emotion, ind = calc.calculate(limit_up=40, limit_down=0, broken=0, max_streak=4)
        assert emotion == MarketEmotion.ADVANCE

    def test_retreat(self) -> None:
        calc = SentimentCalculator()
        emotion, ind = calc.calculate(limit_up=25, limit_down=12, broken=15, max_streak=3)
        assert emotion == MarketEmotion.RETREAT

    def test_climax(self) -> None:
        calc = SentimentCalculator()
        emotion, ind = calc.calculate(limit_up=90, limit_down=3, broken=15, max_streak=7)
        assert emotion == MarketEmotion.CLIMAX

    def test_high_volatility(self) -> None:
        calc = SentimentCalculator()
        emotion, ind = calc.calculate(limit_up=55, limit_down=10, broken=20, max_streak=5)
        assert emotion == MarketEmotion.HIGH_VOLATILITY

    def test_repair_from_ice(self) -> None:
        calc = SentimentCalculator()
        emotion, ind = calc.calculate(
            limit_up=30, limit_down=10, broken=8, max_streak=3,
            prev_emotion=MarketEmotion.ICE,
        )
        assert emotion == MarketEmotion.REPAIR

    def test_indicators_structure(self) -> None:
        calc = SentimentCalculator()
        _, ind = calc.calculate(limit_up=50, limit_down=10, broken=15, max_streak=4)
        assert "limit_up_count" in ind
        assert "limit_down_count" in ind
        assert "broken_board_ratio" in ind
        assert "max_streak" in ind
        assert "advance_ratio" in ind


class TestLimitDetector:
    def test_detect_limit_up(
        self, db_session: Session, security_fixture: Security, bars_fixture: None
    ) -> None:
        detector = LimitDetector(db_session)
        result = detector.detect(_TRADE_DATE)
        assert result.stats["limit_up"] >= 1
        assert len(result.limit_events) >= 1

    def test_first_board_classification(
        self, db_session: Session, security_fixture: Security, bars_fixture: None
    ) -> None:
        detector = LimitDetector(db_session)
        result = detector.detect(_TRADE_DATE)
        first_boards = [
            event
            for event in result.limit_events
            if event.event_type == LimitEventType.FIRST_BOARD
        ]
        assert len(first_boards) > 0

    def test_empty_on_no_bars(self, db_session: Session) -> None:
        detector = LimitDetector(db_session)
        result = detector.detect(_TRADE_DATE)
        assert result.stats["limit_up"] == 0
        assert result.stats["broken"] == 0


class TestSectorAnalyzer:
    def test_analyze_empty(self, db_session: Session) -> None:
        analyzer = SectorAnalyzer(db_session)
        snaps = analyzer.analyze(_TRADE_DATE, [])
        assert len(snaps) == 0

    def test_analyze_with_events(self, db_session: Session) -> None:
        events = [
            LimitEvent(
                security_code="600000", security_name="测试股份",
                trade_date=_TRADE_DATE,
                event_type=LimitEventType.FIRST_BOARD,
                board_count=1, sector_code="BK001",
                source="test", observed_at=datetime.now(_UTC),
            ),
            LimitEvent(
                security_code="600001", security_name="测试B",
                trade_date=_TRADE_DATE,
                event_type=LimitEventType.SECOND_BOARD,
                board_count=2, sector_code="BK001",
                source="test", observed_at=datetime.now(_UTC),
            ),
        ]
        analyzer = SectorAnalyzer(db_session)
        snaps = analyzer.analyze(_TRADE_DATE, events)
        assert len(snaps) == 1  # one sector
        assert snaps[0].sector_code == "BK001"
        assert snaps[0].limit_up_count == 2
        assert snaps[0].max_board == 2
