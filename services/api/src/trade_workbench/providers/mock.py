"""MockProvider：生成本地开发用的模拟市场数据。

DESIGN.md M1：本轮先完成 Provider 协议与模拟 Provider，
外部真实 Provider 在后续接入。
"""

from __future__ import annotations

import math
import random
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from trade_workbench.providers.base import (
    BarResult,
    BarRow,
    DataStatus,
    EventResult,
    EventType,
    MarketSnapshotResult,
    MarketSnapshotRow,
    Provider,
    ProviderContext,
    SecurityInfo,
    SecurityListResult,
    TradingCalendarResult,
)

_UTC = UTC

# 种子化以保持每次启动相同的股票列表/行情曲线
_SEED = 42


def _stable_rng(trade_date: date) -> random.Random:
    return random.Random(_SEED + int(trade_date.strftime("%Y%m%d")))


# ---- 模拟证券主数据 ----

_MOCK_SECURITIES: list[SecurityInfo] = [
    SecurityInfo("600000", "浦发银行", "SSE", "main", "active", date(1999, 11, 10)),
    SecurityInfo("600036", "招商银行", "SSE", "main", "active", date(2002, 4, 9)),
    SecurityInfo("600519", "贵州茅台", "SSE", "main", "active", date(2001, 8, 27)),
    SecurityInfo("601318", "中国平安", "SSE", "main", "active", date(2007, 3, 1)),
    SecurityInfo("601398", "工商银行", "SSE", "main", "active", date(2006, 10, 27)),
    SecurityInfo("601857", "中国石油", "SSE", "main", "active", date(2007, 11, 5)),
    SecurityInfo("603259", "药明康德", "SSE", "main", "active", date(2018, 5, 8)),
    SecurityInfo("600150", "中国船舶", "SSE", "main", "active", date(1998, 5, 20)),
    SecurityInfo("600276", "恒瑞医药", "SSE", "main", "active", date(2000, 10, 18)),
    SecurityInfo("601012", "隆基绿能", "SSE", "main", "active", date(2012, 4, 11)),
    SecurityInfo("300750", "宁德时代", "SZSE", "main", "active", date(2018, 6, 11)),
    SecurityInfo("000001", "平安银行", "SZSE", "main", "active", date(1991, 4, 3)),
    SecurityInfo("000002", "万科A", "SZSE", "main", "active", date(1991, 1, 29)),
    SecurityInfo("000858", "五粮液", "SZSE", "main", "active", date(1998, 4, 27)),
    SecurityInfo("002415", "海康威视", "SZSE", "main", "active", date(2010, 5, 28)),
    SecurityInfo("002475", "立讯精密", "SZSE", "main", "active", date(2010, 9, 15)),
    SecurityInfo("002594", "比亚迪", "SZSE", "main", "active", date(2011, 6, 30)),
    SecurityInfo("300059", "东方财富", "SZSE", "main", "active", date(2010, 3, 19)),
    SecurityInfo("000725", "京东方A", "SZSE", "main", "active", date(1997, 6, 10)),
    SecurityInfo("601899", "紫金矿业", "SSE", "main", "active", date(2008, 4, 25)),
    # 两只 ST 用于测试风险警示筛选
    SecurityInfo("600666", "ST奥瑞德", "SSE", "main", "active",
                 date(1993, 7, 12), is_risk_warning=True),
    SecurityInfo("002089", "ST新海", "SZSE", "main", "active",
                 date(2006, 11, 30), is_risk_warning=True),
]

_STOCK_LOOKUP = {s.code: s for s in _MOCK_SECURITIES}


# ---- 交易日历 ----

def _is_weekend(d: date) -> bool:
    return d.weekday() >= 5


# 少量 A 股典型假期（仅用于模拟）
_HOLIDAYS: set[date] = {
    date(2026, 1, 1), date(2026, 1, 2),
    date(2026, 1, 29), date(2026, 1, 30),
    date(2026, 4, 6),
    date(2026, 5, 1), date(2026, 5, 4), date(2026, 5, 5),
    date(2026, 6, 22),
    date(2026, 9, 25),
    date(2026, 10, 1), date(2026, 10, 2), date(2026, 10, 5), date(2026, 10, 6), date(2026, 10, 7),
}


def _is_trade_day(d: date) -> bool:
    return not _is_weekend(d) and d not in _HOLIDAYS


# ---- 生成模拟行情 ----

_INITIAL_PRICES = {
    "600000": Decimal("12.50"),
    "600036": Decimal("42.00"),
    "600519": Decimal("1680.00"),
    "601318": Decimal("52.00"),
    "601398": Decimal("5.80"),
    "601857": Decimal("8.20"),
    "603259": Decimal("65.00"),
    "600150": Decimal("28.00"),
    "600276": Decimal("48.00"),
    "601012": Decimal("22.00"),
    "300750": Decimal("210.00"),
    "000001": Decimal("13.00"),
    "000002": Decimal("18.00"),
    "000858": Decimal("160.00"),
    "002415": Decimal("35.00"),
    "002475": Decimal("32.00"),
    "002594": Decimal("270.00"),
    "300059": Decimal("16.00"),
    "000725": Decimal("4.50"),
    "601899": Decimal("18.00"),
    "600666": Decimal("1.80"),
    "002089": Decimal("0.95"),
}


def _generate_bars(code: str, start: date, end: date) -> list[BarRow]:
    """生成日线数据，每只股票使用确定性伪随机以确保可重复。"""
    rng = random.Random(_SEED + hash(code) % (2**31))
    base_price = float(_INITIAL_PRICES.get(code, Decimal("10.00")))
    # 整体趋势（随机但确定）
    trend = rng.uniform(-0.0003, 0.0008)
    volatility = rng.uniform(0.015, 0.035)
    current = base_price * rng.uniform(0.85, 1.15)

    rows: list[BarRow] = []
    cursor = start
    while cursor <= end:
        if not _is_trade_day(cursor):
            cursor += timedelta(days=1)
            continue

        day_rng = _stable_rng(cursor)
        daily_return = day_rng.gauss(trend, volatility)
        open_price = round(current, 2)
        close_price = round(open_price * math.exp(daily_return), 2)
        hl_range = abs(day_rng.gauss(0, volatility * 0.5))
        high_price = round(max(open_price, close_price) * (1 + hl_range), 2)
        low_price = round(min(open_price, close_price) * (1 - hl_range), 2)
        volume = Decimal(str(round(max(100000, day_rng.gauss(5_000_000, 2_000_000)), 2)))
        amount = Decimal(str(round(float(volume) * close_price, 2)))

        observed_at = datetime.combine(cursor, datetime.min.time()).replace(tzinfo=_UTC)

        rows.append(
            BarRow(
                observed_at=observed_at,
                open=Decimal(str(open_price)),
                high=Decimal(str(high_price)),
                low=Decimal(str(low_price)),
                close=Decimal(str(close_price)),
                volume=volume,
                amount=amount,
            )
        )

        current = close_price
        cursor += timedelta(days=1)

    return rows


def _generate_snapshot(trade_date: date) -> MarketSnapshotRow:
    rng = _stable_rng(trade_date)
    limit_up_count = rng.randint(25, 75)
    limit_down_count = rng.randint(3, 25)
    # 炸板数量不超过涨停数
    broken_board_count = rng.randint(5, min(limit_up_count, 30))
    max_streak = rng.randint(3, 9)
    return MarketSnapshotRow(
        trade_date=trade_date,
        limit_up_count=limit_up_count,
        limit_down_count=limit_down_count,
        broken_board_count=broken_board_count,
        max_streak=max_streak,
    )


# ---- MockProvider ----

class MockProvider(Provider):
    """本地开发用模拟数据源。

    生成确定的（可重复的）证券、交易日历、K线和市场快照。
    公告/新闻/研报在 MVP 阶段返回空列表。
    """

    def __init__(self) -> None:
        super().__init__("mock")
        self._fetched_at = datetime.now(_UTC)
        self._source = "mock-provider"

    # ---- 证券主数据 ----

    def fetch_securities(self, ctx: ProviderContext | None = None) -> SecurityListResult:
        return SecurityListResult(
            status=DataStatus.OK,
            data=list(_MOCK_SECURITIES),
            source=self._source,
            fetched_at=self._fetched_at,
            raw_id=f"mock-securities-{self._fetched_at.strftime('%Y%m%d')}",
        )

    # ---- 交易日历 ----

    def fetch_trading_calendar(
        self,
        start: date,
        end: date,
        exchange: str | None = None,
        ctx: ProviderContext | None = None,
    ) -> TradingCalendarResult:
        trade_days: list[date] = []
        cursor = start
        while cursor <= end:
            if _is_trade_day(cursor):
                trade_days.append(cursor)
            cursor += timedelta(days=1)

        if not trade_days:
            return TradingCalendarResult(
                status=DataStatus.NO_DATA,
                source=self._source,
                fetched_at=self._fetched_at,
                raw_id=f"mock-calendar-{start}-{end}",
            )

        return TradingCalendarResult(
            status=DataStatus.OK,
            data=trade_days,
            source=self._source,
            fetched_at=self._fetched_at,
            raw_id=f"mock-calendar-{start}-{end}",
        )

    # ---- 行情 ----

    def fetch_bars(
        self,
        code: str,
        start: date,
        end: date,
        period: str = "daily",
        ctx: ProviderContext | None = None,
    ) -> BarResult:
        if period != "daily":
            return BarResult(
                status=DataStatus.NO_DATA,
                source=self._source,
                fetched_at=self._fetched_at,
                raw_id=f"mock-bars-{code}-{start}-{end}",
                errors=[f"MockProvider 仅支持 daily 周期，收到: {period}"],
            )

        if code not in _STOCK_LOOKUP:
            return BarResult(
                status=DataStatus.NO_DATA,
                source=self._source,
                fetched_at=self._fetched_at,
                raw_id=f"mock-bars-{code}-{start}-{end}",
                errors=[f"未找到证券 {code}"],
            )

        rows = _generate_bars(code, start, end)
        status = DataStatus.OK if rows else DataStatus.NO_DATA

        return BarResult(
            status=status,
            data=rows,
            source=self._source,
            observed_at=rows[-1].observed_at if rows else None,
            fetched_at=self._fetched_at,
            raw_id=f"mock-bars-{code}-{start}-{end}",
        )

    # ---- 市场快照 ----

    def fetch_market_snapshot(
        self,
        trade_date: date,
        ctx: ProviderContext | None = None,
    ) -> MarketSnapshotResult:
        if not _is_trade_day(trade_date):
            return MarketSnapshotResult(
                status=DataStatus.NO_DATA,
                source=self._source,
                fetched_at=self._fetched_at,
                raw_id=f"mock-snapshot-{trade_date}",
                errors=[f"{trade_date} 不是交易日"],
            )

        row = _generate_snapshot(trade_date)
        return MarketSnapshotResult(
            status=DataStatus.OK,
            data=[row],
            source=self._source,
            observed_at=datetime.combine(trade_date, datetime.min.time()).replace(tzinfo=_UTC),
            fetched_at=self._fetched_at,
            raw_id=f"mock-snapshot-{trade_date}",
        )

    # ---- 公告/新闻/研报 (MVP 阶段返回空) ----

    def fetch_events(
        self,
        event_type: EventType,
        start: date,
        end: date,
        securities: list[str] | None = None,
        ctx: ProviderContext | None = None,
    ) -> EventResult:
        return EventResult(
            status=DataStatus.NO_DATA,
            data=[],
            source=self._source,
            fetched_at=self._fetched_at,
            raw_id=f"mock-events-{event_type}-{start}-{end}",
            errors=["MockProvider 暂不支持事件数据，将在 M4 阶段接入"],
        )
