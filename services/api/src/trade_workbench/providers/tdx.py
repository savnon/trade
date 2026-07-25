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


@dataclass
class McpQuoteSnapshot:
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
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    amount: Decimal


class TdxProvider(Provider):
    """TDX provider shell.

    This class only returns real callback data. If a callback is not configured,
    it returns NO_DATA instead of generating synthetic market data.
    """

    QuoteCallback = Callable[[list[str]], list[McpQuoteSnapshot]]
    KlineCallback = Callable[[str, date, date], list[McpKlineRow]]
    SnapshotStatsCallback = Callable[[date], MarketSnapshotRow | None]

    def __init__(self) -> None:
        super().__init__("tdx")
        self._quote_callback: TdxProvider.QuoteCallback | None = None
        self._kline_callback: TdxProvider.KlineCallback | None = None
        self._snapshot_callback: TdxProvider.SnapshotStatsCallback | None = None

    def set_quote_callback(self, cb: QuoteCallback) -> None:
        self._quote_callback = cb

    def set_kline_callback(self, cb: KlineCallback) -> None:
        self._kline_callback = cb

    def set_snapshot_callback(self, cb: SnapshotStatsCallback) -> None:
        self._snapshot_callback = cb

    def fetch_securities(self, ctx: ProviderContext | None = None) -> SecurityListResult:
        return ProviderResult(
            status=DataStatus.NO_DATA,
            data=[],
            source="tdx",
            observed_at=datetime.now(_UTC),
            fetched_at=datetime.now(_UTC),
            raw_id="tdx-securities-v1",
            errors=["TDX securities callback is not configured."],
        )

    def fetch_trading_calendar(
        self,
        start: date,
        end: date,
        exchange: str | None = None,
        ctx: ProviderContext | None = None,
    ) -> TradingCalendarResult:
        return ProviderResult(
            status=DataStatus.NO_DATA,
            data=[],
            source="tdx",
            observed_at=datetime.now(_UTC),
            fetched_at=datetime.now(_UTC),
            raw_id=f"tdx-calendar-{start}-{end}",
            errors=["TDX kline callback is not configured."],
        )

    def fetch_bars(
        self,
        code: str,
        start: date,
        end: date,
        period: str = "daily",
        ctx: ProviderContext | None = None,
    ) -> BarResult:
        if self._kline_callback is None:
            return ProviderResult(
                status=DataStatus.NO_DATA,
                data=[],
                source="tdx",
                observed_at=datetime.now(_UTC),
                fetched_at=datetime.now(_UTC),
                raw_id=f"tdx-kline-{code}",
                errors=["TDX kline callback is not configured."],
            )
        try:
            rows = self._kline_callback(code, start, end)
        except Exception as exc:
            logger.warning("tdx kline failed for %s: %s", code, exc)
            return ProviderResult(
                status=DataStatus.UPSTREAM_ERROR,
                data=[],
                source="tdx",
                observed_at=datetime.now(_UTC),
                fetched_at=datetime.now(_UTC),
                raw_id=f"tdx-kline-{code}",
                errors=[str(exc)],
            )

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

    def fetch_market_snapshot(
        self,
        trade_date: date,
        ctx: ProviderContext | None = None,
    ) -> MarketSnapshotResult:
        if self._snapshot_callback is None:
            return ProviderResult(
                status=DataStatus.NO_DATA,
                data=[],
                source="tdx",
                observed_at=datetime.now(_UTC),
                fetched_at=datetime.now(_UTC),
                raw_id=f"tdx-snapshot-{trade_date}",
                errors=["TDX snapshot callback is not configured."],
            )
        try:
            row = self._snapshot_callback(trade_date)
        except Exception as exc:
            logger.warning("tdx snapshot failed for %s: %s", trade_date, exc)
            return ProviderResult(
                status=DataStatus.UPSTREAM_ERROR,
                data=[],
                source="tdx",
                observed_at=datetime.now(_UTC),
                fetched_at=datetime.now(_UTC),
                raw_id=f"tdx-snapshot-{trade_date}",
                errors=[str(exc)],
            )
        return ProviderResult(
            status=DataStatus.OK if row else DataStatus.NO_DATA,
            data=[row] if row else [],
            source="tdx",
            observed_at=datetime.now(_UTC),
            fetched_at=datetime.now(_UTC),
            raw_id=f"tdx-snapshot-{trade_date}",
        )

    def fetch_events(
        self,
        event_type: EventType,
        start: date,
        end: date,
        securities: list[str] | None = None,
        ctx: ProviderContext | None = None,
    ) -> EventResult:
        return ProviderResult(
            status=DataStatus.NO_DATA,
            data=[],
            source="tdx",
            observed_at=datetime.now(_UTC),
            fetched_at=datetime.now(_UTC),
            raw_id=f"tdx-events-{event_type}",
        )
