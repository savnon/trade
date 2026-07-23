"""IngestService 集成测试。

验证 Provider → DB 的采集编排流程。
"""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from trade_workbench.domain.models import Bar, Security, TradingCalendar
from trade_workbench.ingest import IngestService
from trade_workbench.providers.mock import MockProvider


def test_ingest_securities(session: Session) -> None:
    provider = MockProvider()
    service = IngestService(session)

    report = service.ingest_securities(provider)

    assert report.ok
    assert report.upserted > 0

    count = session.scalar(select(func.count()).select_from(Security))
    assert count > 0

    # ST 证券正确标记
    st = session.scalar(select(Security).where(Security.code == "600666"))
    assert st is not None
    assert st.is_risk_warning is True


def test_ingest_securities_idempotent(session: Session) -> None:
    provider = MockProvider()
    service = IngestService(session)

    report1 = service.ingest_securities(provider)
    report2 = service.ingest_securities(provider)

    assert report2.upserted == 0
    assert report2.skipped == report1.upserted + report1.skipped


def test_ingest_trading_calendar(session: Session) -> None:
    provider = MockProvider()
    service = IngestService(session)

    report = service.ingest_trading_calendar(provider, date(2026, 7, 1), date(2026, 7, 31))

    assert report.ok
    assert report.upserted >= 15  # 31 天去掉周末和假期，至少有 15 个交易日

    count = session.scalar(
        select(func.count()).select_from(TradingCalendar)
    )
    assert count >= report.upserted  # 每个交易日有 SSE/SZSE 两条记录


def test_ingest_bars_after_securities(session: Session) -> None:
    provider = MockProvider()
    service = IngestService(session)

    # 先注册证券
    service.ingest_securities(provider)

    report = service.ingest_bars(provider, "600000", date(2026, 7, 13), date(2026, 7, 21))

    assert report.ok
    assert report.upserted > 0

    bars = session.scalars(
        select(Bar).where(Bar.security_id.is_not(None)).order_by(Bar.observed_at)
    ).all()
    assert len(bars) > 0
    assert bars[0].close > 0


def test_ingest_bars_unknown_code_graceful(session: Session) -> None:
    provider = MockProvider()
    service = IngestService(session)

    report = service.ingest_bars(provider, "999999", date(2026, 7, 1), date(2026, 7, 31))

    assert not report.ok
    assert len(report.errors) > 0


def test_seed_all_runs_end_to_end(session: Session) -> None:
    provider = MockProvider()
    service = IngestService(session)

    reports = service.seed_all(provider, date(2026, 7, 1), date(2026, 7, 10))

    for name in ("securities", "calendar", "bars", "snapshots"):
        assert name in reports
        assert reports[name].finished_at is not None
