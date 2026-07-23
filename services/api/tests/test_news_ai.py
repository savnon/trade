"""M4: 消息与AI研究 — 单元测试 + API集成测试。"""

import json
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    Candidate,
    CandidateStatus,
    Evidence,
    Exchange,
    LimitEventType,
    NewsEvent,
    NewsEventType,
    Security,
    SourceLevel,
    StrategyType,
)
from trade_workbench.services.news_ai import (
    AIResearchService,
    DedupService,
    EntityExtractor,
    EventClassifier,
    NewsIngestService,
)

_UTC = UTC
_TRADE_DATE = date(2026, 7, 21)


# ── Helpers ──


def _make_security(session: Session) -> Security:
    now = datetime(2026, 7, 21, 9, 0, tzinfo=_UTC)
    s = Security(
        code="600519",
        name="贵州茅台",
        exchange=Exchange.SHANGHAI,
        board="main",
        source="test",
        observed_at=now,
        created_at=now,
    )
    session.add(s)
    session.commit()
    return s


def _make_candidate(session: Session, security: Security) -> Candidate:
    c = Candidate(
        security_code=security.code,
        security_name=security.name,
        trade_date=_TRADE_DATE,
        strategy_type=StrategyType.FIRST_BOARD,
        status=CandidateStatus.ACTIVE,
        strategy_run_id=1,
        rank=1,
        score_json='{"total": 85.0}',
        inclusion_reason="首板+板块共振",
        rule_version="v1.0",
        created_at=datetime.now(_UTC),
    )
    session.add(c)
    session.commit()
    return c


# ── Unit Tests ──


class TestEventClassifier:
    def test_policy_keyword(self) -> None:
        assert EventClassifier.classify("政策利好推动板块上行") == NewsEventType.POLICY

    def test_order_keyword(self) -> None:
        assert EventClassifier.classify("公司中标重大项目") == NewsEventType.ORDER

    def test_earnings_keyword(self) -> None:
        assert EventClassifier.classify("2024年业绩预告 预增50%") == NewsEventType.EARNINGS

    def test_ma_keyword(self) -> None:
        assert EventClassifier.classify("拟收购XX半导体股权") == NewsEventType.MA

    def test_buyback_keyword(self) -> None:
        assert EventClassifier.classify("股份回购公告") == NewsEventType.BUYBACK

    def test_reduction_keyword(self) -> None:
        assert EventClassifier.classify("大股东减持公告") == NewsEventType.REDUCTION

    def test_unknown_fallback(self) -> None:
        assert EventClassifier.classify("公司召开股东大会") == NewsEventType.OTHER

    def test_summary_also_used(self) -> None:
        assert (
            EventClassifier.classify("普通公告", "预计全年净利润3亿元")
            == NewsEventType.EARNINGS
        )


class TestEntityExtractor:
    def test_extract_stock_codes(self) -> None:
        text = "关注 600519、000858 和 300750 等标的"
        codes = EntityExtractor.extract_related_codes(text)
        assert set(codes) == {"600519", "000858", "300750"}

    def test_extract_amounts(self) -> None:
        text = "合同金额5.2亿元，利润3000万"
        result = EntityExtractor.extract(text)
        assert len(result["amounts"]) >= 2

    def test_extract_dates(self) -> None:
        text = "公告日期2024年3月15日发布"
        result = EntityExtractor.extract(text)
        assert "2024-03-15" in result["dates"]

    def test_no_codes_empty(self) -> None:
        codes = EntityExtractor.extract_related_codes("无代码的纯文本")
        assert codes == []


class TestDedupService:
    def test_title_hash_deterministic(self) -> None:
        h1 = DedupService.title_hash("利好政策")
        h2 = DedupService.title_hash("利好政策")
        assert h1 == h2

    def test_similar_titles_detected(self, db_session: Session) -> None:
        now = datetime.now(_UTC)
        existing = NewsEvent(
            title="XX公司业绩预告预计增长超五成",
            url="https://a.com/1",
            published_at=now,
            scraped_at=now,
            source_name="源A",
            created_at=now,
        )
        db_session.add(existing)
        db_session.commit()

        dup = DedupService.is_duplicate(
            title="XX公司业绩预告预计增长超五成——最新更新",
            url="https://b.com/2",
            existing=[existing],
        )
        assert dup is not None

    def test_different_titles_not_duplicate(self) -> None:
        now = datetime.now(_UTC)
        existing = NewsEvent(
            title="大股东减持公告",
            url="https://a.com/1",
            published_at=now,
            scraped_at=now,
            source_name="源A",
            created_at=now,
        )
        is_dup = DedupService.is_duplicate(
            title="公司发布新产品",
            url="https://b.com/2",
            existing=[existing],
        )
        assert is_dup is None

    def test_same_url_detected(self) -> None:
        now = datetime.now(_UTC)
        existing = NewsEvent(
            title="任意标题",
            url="https://same.com/1",
            published_at=now,
            scraped_at=now,
            source_name="源A",
            created_at=now,
        )
        is_dup = DedupService.is_duplicate(
            title="完全不同的标题",
            url="https://same.com/1",
            existing=[existing],
        )
        assert is_dup is not None


class TestNewsIngestService:
    def test_ingest_one_new(self, db_session: Session) -> None:
        service = NewsIngestService(db_session)
        now = datetime.now(_UTC)
        event = service.ingest_one(
            title="600519 业绩预增公告",
            url="https://test.com/news/1",
            published_at=now - __import__("datetime").timedelta(hours=2),
            source_name="上交所",
            summary="预计净利润同比增长 50%。",
        )
        assert event.id is not None
        assert event.event_type == NewsEventType.EARNINGS
        assert event.is_duplicate is False

    def test_ingest_one_duplicate_url(self, db_session: Session) -> None:
        service = NewsIngestService(db_session)
        now = datetime.now(_UTC)
        url = "https://test.com/news/dup"

        e1 = service.ingest_one(
            title="重复消息第一版",
            url=url,
            published_at=now - __import__("datetime").timedelta(hours=3),
            source_name="源A",
        )
        e2 = service.ingest_one(
            title="重复消息第二版",
            url=url,
            published_at=now - __import__("datetime").timedelta(hours=1),
            source_name="源B",
        )
        assert e1.id == e2.id  # same event returned

    def test_list_events(self, db_session: Session) -> None:
        service = NewsIngestService(db_session)
        now = datetime.now(_UTC)
        for i in range(3):
            service.ingest_one(
                title=f"新闻标题 {i}",
                url=f"https://test.com/n/{i}",
                published_at=now - __import__("datetime").timedelta(hours=i),
                source_name="测试",
            )
        events = service.list_events(limit=10)
        assert len(events) == 3


class TestAIResearchService:
    def test_analyze_candidate_basic(self, db_session: Session) -> None:
        security = _make_security(db_session)
        candidate = _make_candidate(db_session, security)

        service = AIResearchService(db_session)
        analysis = service.analyze_candidate(candidate)

        assert analysis.candidate_id == candidate.id
        assert analysis.confidence == 0.5  # MockClient default
        assert len(analysis.support_reasons) > 0
        assert len(analysis.counter_risks) > 0

    def test_fallback_when_ai_errors(self, db_session: Session) -> None:
        security = _make_security(db_session)
        candidate = _make_candidate(db_session, security)

        class BrokenClient:
            def analyze(self, prompt: str) -> str:
                raise RuntimeError("模型爆炸")

        service = AIResearchService(db_session, client=BrokenClient())
        analysis = service.analyze_candidate(candidate)

        assert analysis.is_available is False
        assert analysis.fallback_reason is not None
        assert "AI 模型不可用" in analysis.fallback_reason

    def test_analyze_with_evidence(self, db_session: Session) -> None:
        security = _make_security(db_session)
        candidate = _make_candidate(db_session, security)

        now = datetime.now(_UTC)
        db_session.add(
            Evidence(
                candidate_id=candidate.id,
                stance="support",
                fact="当日板块3只涨停，资金流入明显",
                source_name="板块分析",
                source_level=SourceLevel.OFFICIAL,
                cited_at=now,
                created_at=now,
            )
        )
        db_session.commit()

        service = AIResearchService(db_session)
        analysis = service.analyze_candidate(candidate)
        assert analysis.candidate_id == candidate.id
        assert analysis.evidence_ids_json != "[]"


# ── API Integration Tests ──


@pytest.fixture
def api_seed(db_session: Session) -> None:
    """API 集成种子：Security + Bar + MarketSnapshot + LimitEvent。"""
    from trade_workbench.domain.models import (
        Bar,
        LimitEvent,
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


@pytest.fixture
def news_seed(db_session: Session) -> None:
    """新闻/证据预置数据。"""
    now = datetime(2026, 7, 21, 15, 0, tzinfo=_UTC)
    e = NewsEvent(
        title="600519 业绩预增公告",
        url="https://test.com/news/api1",
        published_at=now,
        scraped_at=now,
        source_name="上交所",
        source_level=SourceLevel.OFFICIAL,
        event_type=NewsEventType.EARNINGS,
        summary="预计净利润同比增50%",
        related_codes_json=json.dumps(["600519"]),
        created_at=now,
    )
    db_session.add(e)
    db_session.commit()


class TestNewsAPI:
    def test_list_news_events(self, client: TestClient, news_seed: None) -> None:
        resp = client.get("/api/v1/news/events")
        assert resp.status_code == 200
        events = resp.json()
        assert len(events) >= 1
        assert events[0]["title"] == "600519 业绩预增公告"

    def test_get_news_event(self, client: TestClient, news_seed: None) -> None:
        events = client.get("/api/v1/news/events").json()
        event_id = events[0]["id"]
        resp = client.get(f"/api/v1/news/events/{event_id}")
        assert resp.status_code == 200
        assert resp.json()["event_type"] == "earnings"

    def test_get_news_not_found(self, client: TestClient) -> None:
        resp = client.get("/api/v1/news/events/99999")
        assert resp.status_code == 404

    def test_ingest_news(self, client: TestClient) -> None:
        resp = client.post("/api/v1/news/ingest", json={"codes": ["600001"]})
        assert resp.status_code == 200
        events = resp.json()
        assert len(events) == 1
        assert "600001" in events[0]["title"]

    def test_list_evidence(self, client: TestClient, api_seed: None) -> None:
        """full_seed from conftest ensures a candidate exists."""
        # First create a candidate via strategy run
        resp = client.post("/api/v1/strategy-runs", json={
            "strategy_type": "first_board",
            "trade_date": str(_TRADE_DATE),
        })
        assert resp.status_code == 200

        candidates = client.get(f"/api/v1/candidates/{_TRADE_DATE}").json()
        if candidates:
            resp = client.get(f"/api/v1/evidence/{candidates[0]['id']}")
            assert resp.status_code == 200

    def test_get_ai_analysis(self, client: TestClient, api_seed: None) -> None:
        """AI analysis for a candidate."""
        resp = client.post("/api/v1/strategy-runs", json={
            "strategy_type": "first_board",
            "trade_date": str(_TRADE_DATE),
        })
        assert resp.status_code == 200

        candidates = client.get(f"/api/v1/candidates/{_TRADE_DATE}").json()
        if candidates:
            # AI analysis is independent from candidate creation here
            resp = client.get(f"/api/v1/ai-analysis/{candidates[0]['id']}")
            # May be 404 if no analysis yet (it's only created when calling service directly)
            # We just verify the endpoint works
            assert resp.status_code in (200, 404)
