from __future__ import annotations

import importlib
import re
import time
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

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


class AkShareProvider(Provider):
    """AkShare-backed A-share data provider."""

    def __init__(self) -> None:
        super().__init__("akshare")
        self._source = "akshare"

    def fetch_securities(self, ctx: ProviderContext | None = None) -> SecurityListResult:
        fetched_at = datetime.now(_UTC)
        try:
            ak = self._ak()
            frame = self._retry(lambda: ak.stock_info_a_code_name())
            sector_map = self._sector_map(ak)
            rows: list[SecurityInfo] = []
            for item in self._records(frame):
                code = str(self._pick(item, "code", "证券代码", "代码") or "").zfill(6)
                name = str(self._pick(item, "name", "证券简称", "名称") or "").strip()
                if not code or code == "000000" or not name:
                    continue
                exchange = "SSE" if code.startswith(("6", "9")) else "SZSE"
                rows.append(
                    SecurityInfo(
                        code=code,
                        name=name,
                        exchange=exchange,
                        board=self._board(code),
                        status="active",
                        sector=sector_map.get(code),
                        is_risk_warning=name.upper().startswith(("ST", "*ST")),
                    )
                )
            return SecurityListResult(
                status=DataStatus.OK if rows else DataStatus.NO_DATA,
                data=rows,
                source=self._source,
                fetched_at=fetched_at,
                raw_id=f"akshare-securities-{fetched_at:%Y%m%d}",
            )
        except Exception as exc:
            return self._error(SecurityListResult, "securities", exc, fetched_at)

    def fetch_trading_calendar(
        self,
        start: date,
        end: date,
        exchange: str | None = None,
        ctx: ProviderContext | None = None,
    ) -> TradingCalendarResult:
        fetched_at = datetime.now(_UTC)
        try:
            ak = self._ak()
            frame = self._retry(lambda: ak.tool_trade_date_hist_sina())
            days: list[date] = []
            for item in self._records(frame):
                value = self._pick(item, "trade_date", "交易日", "date")
                parsed = self._to_date(value)
                if parsed and start <= parsed <= end:
                    days.append(parsed)
            days = sorted(set(days))
            return TradingCalendarResult(
                status=DataStatus.OK if days else DataStatus.NO_DATA,
                data=days,
                source=self._source,
                fetched_at=fetched_at,
                raw_id=f"akshare-calendar-{start}-{end}",
            )
        except Exception as exc:
            return self._error(TradingCalendarResult, f"calendar-{start}-{end}", exc, fetched_at)

    def fetch_bars(
        self,
        code: str,
        start: date,
        end: date,
        period: str = "daily",
        ctx: ProviderContext | None = None,
    ) -> BarResult:
        fetched_at = datetime.now(_UTC)
        try:
            ak = self._ak()
            source = self._source
            if period == "daily":
                try:
                    frame = self._retry(
                        lambda: ak.stock_zh_a_hist(
                            symbol=code,
                            period="daily",
                            start_date=start.strftime("%Y%m%d"),
                            end_date=end.strftime("%Y%m%d"),
                            adjust="qfq",
                        )
                    )
                except Exception:
                    frame = self._retry(
                        lambda: ak.stock_zh_a_hist_tx(
                            symbol=self._tx_symbol(code),
                            start_date=start.strftime("%Y%m%d"),
                            end_date=end.strftime("%Y%m%d"),
                            adjust="qfq",
                        )
                    )
                    source = "akshare_tx"
            else:
                frame = self._retry(
                    lambda: ak.stock_zh_a_hist_min_em(
                        symbol=code,
                        period=self._minute_period(period),
                        start_date=f"{start:%Y-%m-%d} 09:30:00",
                        end_date=f"{end:%Y-%m-%d} 15:00:00",
                        adjust="qfq",
                    )
                )
            rows = [row for item in self._records(frame) if (row := self._bar_row(item))]
            return BarResult(
                status=DataStatus.OK if rows else DataStatus.NO_DATA,
                data=rows,
                source=source,
                observed_at=rows[-1].observed_at if rows else None,
                fetched_at=fetched_at,
                raw_id=f"akshare-bars-{code}-{period}-{start}-{end}",
            )
        except Exception as exc:
            return self._error(BarResult, f"bars-{code}-{start}-{end}", exc, fetched_at)

    def fetch_market_snapshot(
        self,
        trade_date: date,
        ctx: ProviderContext | None = None,
    ) -> MarketSnapshotResult:
        fetched_at = datetime.now(_UTC)
        try:
            pool = self.fetch_limit_up_pool(trade_date)
            row = MarketSnapshotRow(
                trade_date=trade_date,
                limit_up_count=len(pool),
                limit_down_count=0,
                broken_board_count=0,
                max_streak=max([item["board_count"] for item in pool], default=0),
            )
            return MarketSnapshotResult(
                status=DataStatus.OK,
                data=[row],
                source=self._source,
                observed_at=datetime.combine(trade_date, datetime.min.time()).replace(tzinfo=_UTC),
                fetched_at=fetched_at,
                raw_id=f"akshare-snapshot-{trade_date}",
            )
        except Exception as exc:
            return self._error(MarketSnapshotResult, f"snapshot-{trade_date}", exc, fetched_at)

    def fetch_events(
        self,
        event_type: EventType,
        start: date,
        end: date,
        securities: list[str] | None = None,
        ctx: ProviderContext | None = None,
    ) -> EventResult:
        fetched_at = datetime.now(_UTC)
        return EventResult(
            status=DataStatus.NO_DATA,
            data=[],
            source=self._source,
            fetched_at=fetched_at,
            raw_id=f"akshare-events-{event_type}-{start}-{end}",
            errors=["AkShareProvider uses dedicated market-review methods for limit-up pools."],
        )

    def fetch_limit_up_pool(self, trade_date: date) -> list[dict[str, Any]]:
        ak = self._ak()
        frame = self._retry(lambda: ak.stock_zt_pool_em(date=trade_date.strftime("%Y%m%d")))
        rows: list[dict[str, Any]] = []
        for item in self._records(frame):
            code = str(self._pick(item, "代码", "证券代码", "code") or "").zfill(6)
            name = str(self._pick(item, "名称", "证券简称", "name") or "").strip()
            if not code or code == "000000" or not name:
                continue
            board_count = self._int(self._pick(item, "连板数", "连板", "board_count"))
            if board_count <= 0:
                board_count = self._board_count_from_text(
                    self._pick(item, "涨停统计", "涨停原因类别")
                )
            sector = str(self._pick(item, "所属行业", "行业", "板块") or "").strip()
            rows.append(
                {
                    "code": code,
                    "name": name,
                    "board_count": max(1, board_count),
                    "sector": sector or None,
                    "first_touch_time": self._time_text(self._pick(item, "首次封板时间")),
                    "last_seal_time": self._time_text(self._pick(item, "最后封板时间")),
                    "open_count": self._int(self._pick(item, "炸板次数", "打开次数")),
                    "seal_amount": self._decimal(self._pick(item, "封板资金")),
                }
            )
        return rows

    def _ak(self) -> Any:
        try:
            return importlib.import_module("akshare")
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "AkShare is not installed. Install it with `pip install akshare pandas`."
            ) from exc

    def _records(self, frame: Any) -> list[dict[str, Any]]:
        if frame is None or getattr(frame, "empty", True):
            return []
        return list(frame.to_dict(orient="records"))

    def _retry(self, fn: Any, attempts: int = 3) -> Any:
        last_error: Exception | None = None
        for attempt in range(attempts):
            try:
                return fn()
            except Exception as exc:
                last_error = exc
                if attempt < attempts - 1:
                    time.sleep(0.8 * (attempt + 1))
        if last_error is not None:
            raise last_error
        raise RuntimeError("AkShare request failed without an exception.")

    def _bar_row(self, item: dict[str, Any]) -> BarRow | None:
        observed = self._to_datetime(self._pick(item, "日期", "时间", "date", "datetime"))
        if observed is None:
            return None
        return BarRow(
            observed_at=observed,
            open=self._decimal(self._pick(item, "开盘", "open")),
            high=self._decimal(self._pick(item, "最高", "high")),
            low=self._decimal(self._pick(item, "最低", "low")),
            close=self._decimal(self._pick(item, "收盘", "close")),
            volume=self._decimal(self._pick(item, "成交量", "volume", "vol")),
            amount=self._decimal(self._pick(item, "成交额", "amount")),
        )

    def _sector_map(self, ak: Any) -> dict[str, str]:
        sectors: dict[str, str] = {}
        try:
            spot = self._retry(lambda: ak.stock_zh_a_spot_em(), attempts=2)
            for item in self._records(spot):
                code = str(self._pick(item, "代码", "证券代码", "code") or "").zfill(6)
                sector = str(self._pick(item, "所属行业", "行业") or "").strip()
                if code and code != "000000" and sector:
                    sectors[code] = sector
            if sectors:
                return sectors
        except Exception:
            pass

        try:
            industry_frame = self._retry(lambda: ak.stock_board_industry_name_em(), attempts=2)
        except Exception:
            return sectors
        for item in self._records(industry_frame):
            sector = str(self._pick(item, "板块名称", "行业名称", "name") or "").strip()
            if not sector:
                continue
            try:
                constituents = self._retry(
                    lambda sector_name=sector: ak.stock_board_industry_cons_em(
                        symbol=sector_name
                    ),
                    attempts=2,
                )
            except Exception:
                continue
            for row in self._records(constituents):
                code = str(self._pick(row, "代码", "证券代码", "code") or "").zfill(6)
                if code and code != "000000":
                    sectors.setdefault(code, sector)
        return sectors

    def _pick(self, item: dict[str, Any], *keys: str) -> Any:
        for key in keys:
            if key in item:
                return item[key]
        return None

    def _to_date(self, value: Any) -> date | None:
        if isinstance(value, date) and not isinstance(value, datetime):
            return value
        parsed = self._to_datetime(value)
        return parsed.date() if parsed else None

    def _to_datetime(self, value: Any) -> datetime | None:
        if isinstance(value, datetime):
            return value if value.tzinfo else value.replace(tzinfo=_UTC)
        if isinstance(value, date):
            return datetime.combine(value, datetime.min.time()).replace(tzinfo=_UTC)
        if value is None:
            return None
        text = str(value).strip()
        if not text:
            return None
        try:
            return datetime.fromisoformat(text).replace(tzinfo=_UTC)
        except ValueError:
            try:
                return datetime.strptime(text, "%Y%m%d").replace(tzinfo=_UTC)
            except ValueError:
                return None

    def _decimal(self, value: Any) -> Decimal:
        if value is None:
            return Decimal("0")
        try:
            return Decimal(str(value).replace(",", ""))
        except Exception:
            return Decimal("0")

    def _int(self, value: Any) -> int:
        if value is None:
            return 0
        try:
            return int(Decimal(str(value).replace(",", "")))
        except Exception:
            return 0

    def _board_count_from_text(self, value: Any) -> int:
        text = str(value or "")
        match = re.search(r"(\d+)\s*天\s*(\d+)\s*板", text)
        if match:
            return int(match.group(2))
        match = re.search(r"(\d+)\s*板", text)
        if match:
            return int(match.group(1))
        return 1 if text else 0

    def _time_text(self, value: Any) -> str | None:
        text = str(value or "").strip()
        return text or None

    def _minute_period(self, period: str) -> str:
        mapping = {"60m": "60", "30m": "30", "15m": "15", "5m": "5", "1m": "1"}
        if period not in mapping:
            raise ValueError(f"Unsupported AkShare period: {period}")
        return mapping[period]

    def _tx_symbol(self, code: str) -> str:
        prefix = "sh" if code.startswith(("6", "9")) else "sz"
        return f"{prefix}{code}"

    def _board(self, code: str) -> str:
        if code.startswith("3"):
            return "chinext"
        if code.startswith("68"):
            return "star"
        if code.startswith(("8", "4")):
            return "bse"
        return "main"

    def _error(
        self,
        result_type: type[Any],
        raw_id: str,
        exc: Exception,
        fetched_at: datetime,
    ) -> Any:
        return result_type(
            status=DataStatus.UPSTREAM_ERROR,
            data=[],
            source=self._source,
            fetched_at=fetched_at,
            raw_id=f"akshare-{raw_id}",
            errors=[str(exc)],
        )
