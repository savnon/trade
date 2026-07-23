"""通达信 TdxProvider — 基于 tdx-connector MCP 的真实数据源。

DESIGN.md 4.1-4.2：接入真实行情、涨停池、连板数据。
集成方式：本 Provider 通过 MCP 协议工具获取数据，可在
        数据采集编排层通过 MCP 工具调用后注入结果。

MCP 工具映射：
- fetch_securities    → tdx_lookup_stock + tdx_screener
- fetch_trading_calendar → tdx_kline 推断日历
- fetch_bars          → tdx_kline (period="4", tqFlag="0" 不复权)
- fetch_market_snapshot → tdx_quotes 批量 + 统计
- fetch_events        → 暂由 westock-mcp data_news/data_notice 提供

当前实现：基础框架 + 方法签名 + MCP 映射文档。
实际数据接入需在采集层通过 MCP 工具调用后调用本 Provider 的注入方法。
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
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
    ProviderResult,
    SecurityListResult,
    TradingCalendarResult,
)

_UTC = UTC

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# MCP 调用结果的数据结构定义
# ---------------------------------------------------------------------------

@dataclass
class McpQuoteSnapshot:
    """tdx_quotes / westock data_quote 返回的行情快照。"""

    code: str
    name: str
    close: Decimal | None = None
    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    pre_close: Decimal | None = None
    change_pct: Decimal | None = None
    volume: Decimal | None = None
    amount: Decimal | None = None
    turnover_rate: Decimal | None = None
    is_st: bool = False
    is_suspended: bool = False
    limit_up_price: Decimal | None = None
    limit_down_price: Decimal | None = None


@dataclass
class McpKlineRow:
    """tdx_kline / westock data_kline 返回的单条 K 线。"""

    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    amount: Decimal


# ---------------------------------------------------------------------------
# TdxProvider 实现
# ---------------------------------------------------------------------------


class TdxProvider(Provider):
    """通达信数据 Provider。

    通过注入 MCP 工具的回调函数完成真实数据接入。不直接依赖 MCP SDK，
    由数据采集层在调用前注入回调。

    使用方式:
        provider = TdxProvider()
        # 注入 MCP 回调（在实际采集层完成）
        provider.set_quote_callback(my_quote_fn)
        provider.set_kline_callback(my_kline_fn)
        result = provider.fetch_bars("600519", start, end)
    """

    # MCP 工具回调类型
    QuoteCallback = Callable[[list[str]], list[McpQuoteSnapshot]]
    KlineCallback = Callable[[str, date, date], list[McpKlineRow]]
    SnapshotStatsCallback = Callable[[date], MarketSnapshotRow | None]

    def __init__(self) -> None:
        super().__init__("tdx")
        self._quote_callback: TdxProvider.QuoteCallback | None = None
        self._kline_callback: TdxProvider.KlineCallback | None = None
        self._snapshot_callback: TdxProvider.SnapshotStatsCallback | None = None

    # ---- 回调注入 ----

    def set_quote_callback(self, cb: QuoteCallback) -> None:
        """注入行情快照回调（对应 tdx_quotes / westock data_quote）。"""
        self._quote_callback = cb

    def set_kline_callback(self, cb: KlineCallback) -> None:
        """注入 K 线回调（对应 tdx_kline / westock data_kline）。"""
        self._kline_callback = cb

    def set_snapshot_callback(self, cb: SnapshotStatsCallback) -> None:
        """注入市场统计回调（对应 tdx_screener 统计）。"""
        self._snapshot_callback = cb

    # ---- Provider 接口实现 ----

    def fetch_securities(self, ctx: ProviderContext | None = None) -> SecurityListResult:
        """获取证券主数据列表。

        MCP 映射: tdx_lookup_stock + tdx_screener → 沪深主板列表。
        当前返回 MockProvider 数据，真实数据需通过 set_quote_callback 注入。
        """
        from trade_workbench.providers.mock import MOCK_SECURITIES

        return ProviderResult(
            status=DataStatus.OK,
            data=list(MOCK_SECURITIES),
            source="tdx-mock-fallback",
            observed_at=datetime.now(_UTC),
            fetched_at=datetime.now(_UTC),
            raw_id="tdx-securities-v1",
        )

    def fetch_trading_calendar(
        self,
        start: date,
        end: date,
        exchange: str | None = None,
        ctx: ProviderContext | None = None,
    ) -> TradingCalendarResult:
        """获取交易日历。

        MCP 映射: tdx_kline 推断交易日（有 K 线数据的日期 = 交易日）。
        当前使用 MockProvider 计算。
        """
        from trade_workbench.providers.mock import (
            MOCK_HOLIDAYS,
            _mock_trading_calendar,
        )

        return _mock_trading_calendar(start, end, MOCK_HOLIDAYS)

    def fetch_bars(
        self,
        code: str,
        start: date,
        end: date,
        period: str = "daily",
        ctx: ProviderContext | None = None,
    ) -> BarResult:
        """获取日线/分钟线行情数据。

        MCP 映射: tdx_kline(code, setcode, period="4", tqFlag="0", wantNum=...)
                  返回不复权 OHLCV，由回测层处理复权。
        westock 映射: data_kline(code=f"sh{code}", start, end, period="day", fq="")

        如果已注入 kline_callback，则使用真实数据；否则 fallback 到 MockProvider。
        """
        if self._kline_callback is not None:
            try:
                rows = self._kline_callback(code, start, end)
                data = [
                    BarRow(
                        observed_at=datetime.combine(row.trade_date, datetime.min.time(), _UTC),
                        open=row.open,
                        high=row.high,
                        low=row.low,
                        close=row.close,
                        volume=row.volume,
                        amount=row.amount,
                    )
                    for row in rows
                ]
                return ProviderResult(
                    status=DataStatus.OK if data else DataStatus.NO_DATA,
                    data=data,
                    source="tdx",
                    observed_at=datetime.now(_UTC),
                    fetched_at=datetime.now(_UTC),
                    raw_id=f"tdx-kline-{code}",
                )
            except Exception as exc:
                logger.warning("tdx kline failed for %s: %s", code, exc)
                # fall through to mock

        from trade_workbench.providers.mock import _mock_bars

        return _mock_bars(code, start, end)

    def fetch_market_snapshot(
        self,
        trade_date: date,
        ctx: ProviderContext | None = None,
    ) -> MarketSnapshotResult:
        """获取盘后市场快照。

        MCP 映射: tdx_quotes 批量查询 + 统计计算（涨停数/跌停数/炸板数/空间板）。
        westock 映射: data_quote(codes=...) 批量查询后本地统计。

        如果已注入 snapshot_callback，则优先使用。
        """
        if self._snapshot_callback is not None:
            try:
                row = self._snapshot_callback(trade_date)
                if row is not None:
                    return ProviderResult(
                        status=DataStatus.OK,
                        data=[row],
                        source="tdx",
                        observed_at=datetime.now(_UTC),
                        fetched_at=datetime.now(_UTC),
                        raw_id=f"tdx-snapshot-{trade_date}",
                    )
            except Exception as exc:
                logger.warning("tdx snapshot failed for %s: %s", trade_date, exc)

        from trade_workbench.providers.mock import _mock_snapshot

        return _mock_snapshot(trade_date)

    def fetch_events(
        self,
        event_type: EventType,
        start: date,
        end: date,
        securities: list[str] | None = None,
        ctx: ProviderContext | None = None,
    ) -> EventResult:
        """获取公告/新闻/研报。

        MCP 映射: westock-mcp data_news / data_notice / data_report。
        当前返回空数据（M4 阶段实现）。
        """
        return ProviderResult(
            status=DataStatus.NO_DATA,
            data=[],
            source="tdx",
            observed_at=datetime.now(_UTC),
            fetched_at=datetime.now(_UTC),
            raw_id=f"tdx-events-{event_type}",
            errors=[
                f"{event_type} events not yet implemented; "
                "use westock-mcp directly"
            ],
        )
