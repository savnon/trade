"""MockProvider 测试。

验证模拟数据源返回符合协议的数据，确保所有字段完整。
"""

from datetime import date

from trade_workbench.providers.base import DataStatus, EventType
from trade_workbench.providers.mock import _STOCK_LOOKUP, MockProvider, _is_trade_day


def test_fetch_securities_returns_all_mock_stocks() -> None:
    provider = MockProvider()
    result = provider.fetch_securities()

    assert result.status == DataStatus.OK
    assert len(result.data) == len(_STOCK_LOOKUP)
    assert result.source == "mock-provider"
    assert result.fetched_at is not None
    assert result.raw_id.startswith("mock-securities-")

    codes = {s.code for s in result.data}
    assert "600000" in codes
    assert "000002" in codes
    # 风险警示证券
    st_codes = {s.code for s in result.data if s.is_risk_warning}
    assert "600666" in st_codes


def test_fetch_trading_calendar_skips_weekends() -> None:
    provider = MockProvider()
    # 选择一周范围确保包含周末
    start = date(2026, 7, 20)  # 周一
    end = date(2026, 7, 26)    # 周日

    result = provider.fetch_trading_calendar(start, end)
    assert result.status == DataStatus.OK

    trade_dates = set(result.data)
    assert date(2026, 7, 25) not in trade_dates  # 周六
    assert date(2026, 7, 26) not in trade_dates  # 周日
    assert date(2026, 7, 21) in trade_dates  # 周二


def test_fetch_trading_calendar_no_data_for_weekend_range() -> None:
    provider = MockProvider()
    result = provider.fetch_trading_calendar(date(2026, 7, 25), date(2026, 7, 25))
    assert result.status == DataStatus.NO_DATA


def test_fetch_bars_generates_daily_data() -> None:
    provider = MockProvider()
    result = provider.fetch_bars("600000", date(2026, 7, 13), date(2026, 7, 21))

    assert result.status == DataStatus.OK
    assert len(result.data) > 0
    assert result.source == "mock-provider"

    first = result.data[0]
    assert first.open > 0
    assert first.high >= first.low
    assert first.volume > 0
    assert first.amount > 0


def test_fetch_bars_within_range() -> None:
    provider = MockProvider()
    start = date(2026, 7, 21)
    end = date(2026, 7, 21)
    result = provider.fetch_bars("600000", start, end)

    if _is_trade_day(start):
        assert result.status == DataStatus.OK
        assert len(result.data) == 1
    else:
        assert result.status == DataStatus.NO_DATA


def test_fetch_bars_unknown_code_returns_no_data() -> None:
    provider = MockProvider()
    result = provider.fetch_bars("999999", date(2026, 7, 13), date(2026, 7, 21))
    assert result.status == DataStatus.NO_DATA


def test_fetch_bars_non_daily_period_returns_no_data() -> None:
    provider = MockProvider()
    result = provider.fetch_bars("600000", date(2026, 7, 13), date(2026, 7, 21), period="1min")
    assert result.status == DataStatus.NO_DATA


def test_fetch_market_snapshot_generates_data() -> None:
    provider = MockProvider()
    result = provider.fetch_market_snapshot(date(2026, 7, 21))

    if _is_trade_day(date(2026, 7, 21)):
        assert result.status == DataStatus.OK
        row = result.data[0]
        assert row.limit_up_count > 0
        assert row.limit_down_count >= 0
        assert row.broken_board_count >= 0
        assert row.max_streak >= 1
    else:
        assert result.status == DataStatus.NO_DATA


def test_fetch_market_snapshot_non_trade_day_returns_no_data() -> None:
    provider = MockProvider()
    result = provider.fetch_market_snapshot(date(2026, 7, 25))  # 周六
    assert result.status == DataStatus.NO_DATA


def test_fetch_events_returns_no_data_in_mvp() -> None:
    provider = MockProvider()
    result = provider.fetch_events(EventType.NEWS, date(2026, 7, 1), date(2026, 7, 21))
    assert result.status == DataStatus.NO_DATA
    assert len(result.data) == 0
