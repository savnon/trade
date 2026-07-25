from __future__ import annotations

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


class FakeProvider(Provider):
    def __init__(self) -> None:
        super().__init__("fake")
        self.source = "test-provider"
        self.fetched_at = datetime(2026, 7, 25, tzinfo=UTC)

    def fetch_securities(self, ctx: ProviderContext | None = None) -> SecurityListResult:
        return SecurityListResult(
            status=DataStatus.OK,
            data=[
                SecurityInfo(
                    code="000001",
                    name="平安银行",
                    exchange="SZSE",
                    board="main",
                    status="active",
                    sector="银行",
                ),
                SecurityInfo(
                    code="600000",
                    name="浦发银行",
                    exchange="SSE",
                    board="main",
                    status="active",
                    sector="银行",
                ),
                SecurityInfo(
                    code="600666",
                    name="ST测试",
                    exchange="SSE",
                    board="main",
                    status="active",
                    sector="测试",
                    is_risk_warning=True,
                ),
            ],
            source=self.source,
            fetched_at=self.fetched_at,
            raw_id="fake-securities",
        )

    def fetch_trading_calendar(
        self,
        start: date,
        end: date,
        exchange: str | None = None,
        ctx: ProviderContext | None = None,
    ) -> TradingCalendarResult:
        days: list[date] = []
        cursor = start
        while cursor <= end:
            if cursor.weekday() < 5:
                days.append(cursor)
            cursor += timedelta(days=1)
        return TradingCalendarResult(
            status=DataStatus.OK if days else DataStatus.NO_DATA,
            data=days,
            source=self.source,
            fetched_at=self.fetched_at,
            raw_id=f"fake-calendar-{start}-{end}",
        )

    def fetch_bars(
        self,
        code: str,
        start: date,
        end: date,
        period: str = "daily",
        ctx: ProviderContext | None = None,
    ) -> BarResult:
        if period != "daily" or code not in {"000001", "600000", "600666"}:
            return BarResult(
                status=DataStatus.NO_DATA,
                data=[],
                source=self.source,
                fetched_at=self.fetched_at,
                raw_id=f"fake-bars-{code}",
                errors=[f"No fake bars for {code}."],
            )
        rows: list[BarRow] = []
        cursor = start
        price = Decimal("10.00")
        while cursor <= end:
            if cursor.weekday() < 5:
                observed_at = datetime.combine(cursor, datetime.min.time()).replace(tzinfo=UTC)
                close = price + Decimal("0.10")
                rows.append(
                    BarRow(
                        observed_at=observed_at,
                        open=price,
                        high=close + Decimal("0.05"),
                        low=price - Decimal("0.05"),
                        close=close,
                        volume=Decimal("1000000"),
                        amount=close * Decimal("1000000"),
                    )
                )
                price = close
            cursor += timedelta(days=1)
        return BarResult(
            status=DataStatus.OK if rows else DataStatus.NO_DATA,
            data=rows,
            source=self.source,
            observed_at=rows[-1].observed_at if rows else None,
            fetched_at=self.fetched_at,
            raw_id=f"fake-bars-{code}",
        )

    def fetch_market_snapshot(
        self,
        trade_date: date,
        ctx: ProviderContext | None = None,
    ) -> MarketSnapshotResult:
        if trade_date.weekday() >= 5:
            return MarketSnapshotResult(
                status=DataStatus.NO_DATA,
                source=self.source,
                fetched_at=self.fetched_at,
                raw_id=f"fake-snapshot-{trade_date}",
            )
        return MarketSnapshotResult(
            status=DataStatus.OK,
            data=[
                MarketSnapshotRow(
                    trade_date=trade_date,
                    limit_up_count=12,
                    limit_down_count=2,
                    broken_board_count=3,
                    max_streak=4,
                )
            ],
            source=self.source,
            fetched_at=self.fetched_at,
            raw_id=f"fake-snapshot-{trade_date}",
        )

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
            source=self.source,
            fetched_at=self.fetched_at,
            raw_id=f"fake-events-{event_type}",
        )
