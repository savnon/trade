from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from trade_workbench.config import get_settings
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


class TushareProvider(Provider):
    """Tushare Pro HTTP provider using the common api_name endpoint."""

    def __init__(self, token: str | None = None) -> None:
        super().__init__("tushare")
        self._source = "tushare"
        self._token = token if token is not None else get_settings().tushare_token
        self._endpoint = "http://api.tushare.pro"

    def fetch_securities(self, ctx: ProviderContext | None = None) -> SecurityListResult:
        fetched_at = datetime.now(_UTC)
        if error := self._missing_token_error():
            return SecurityListResult(
                status=DataStatus.UPSTREAM_ERROR,
                source=self._source,
                fetched_at=fetched_at,
                errors=[error],
            )
        try:
            payload = self._call(
                "stock_basic",
                {"list_status": "L"},
                "ts_code,symbol,name,industry,market,list_date,exchange",
                ctx,
            )
            rows: list[SecurityInfo] = []
            for item in payload:
                code = str(item.get("symbol") or "").zfill(6)
                name = str(item.get("name") or "").strip()
                if not code or code == "000000" or not name:
                    continue
                exchange = self._exchange(
                    str(item.get("ts_code") or item.get("exchange") or ""), code
                )
                rows.append(
                    SecurityInfo(
                        code=code,
                        name=name,
                        exchange=exchange,
                        board=self._board(code, str(item.get("market") or "")),
                        status="active",
                        sector=str(item.get("industry") or "").strip() or None,
                        listed_on=self._to_date(item.get("list_date")),
                        is_risk_warning=name.upper().startswith(("ST", "*ST")),
                    )
                )
            return SecurityListResult(
                status=DataStatus.OK if rows else DataStatus.NO_DATA,
                data=rows,
                source=self._source,
                fetched_at=fetched_at,
                raw_id=f"tushare-stock_basic-{fetched_at:%Y%m%d}",
            )
        except Exception as exc:
            return self._error(SecurityListResult, "stock_basic", exc, fetched_at)

    def fetch_trading_calendar(
        self,
        start: date,
        end: date,
        exchange: str | None = None,
        ctx: ProviderContext | None = None,
    ) -> TradingCalendarResult:
        fetched_at = datetime.now(_UTC)
        if error := self._missing_token_error():
            return TradingCalendarResult(
                status=DataStatus.UPSTREAM_ERROR,
                source=self._source,
                fetched_at=fetched_at,
                errors=[error],
            )
        try:
            payload = self._call(
                "trade_cal",
                {
                    "exchange": self._calendar_exchange(exchange),
                    "start_date": start.strftime("%Y%m%d"),
                    "end_date": end.strftime("%Y%m%d"),
                    "is_open": "1",
                },
                "cal_date,is_open",
                ctx,
            )
            days = sorted(
                {parsed for item in payload if (parsed := self._to_date(item.get("cal_date")))}
            )
            return TradingCalendarResult(
                status=DataStatus.OK if days else DataStatus.NO_DATA,
                data=days,
                source=self._source,
                fetched_at=fetched_at,
                raw_id=f"tushare-trade_cal-{start}-{end}",
            )
        except Exception as exc:
            return self._error(TradingCalendarResult, f"trade_cal-{start}-{end}", exc, fetched_at)

    def fetch_bars(
        self,
        code: str,
        start: date,
        end: date,
        period: str = "daily",
        ctx: ProviderContext | None = None,
    ) -> BarResult:
        fetched_at = datetime.now(_UTC)
        if error := self._missing_token_error():
            return BarResult(
                status=DataStatus.UPSTREAM_ERROR,
                source=self._source,
                fetched_at=fetched_at,
                errors=[error],
            )
        if period != "daily":
            return BarResult(
                status=DataStatus.NO_DATA,
                source=self._source,
                fetched_at=fetched_at,
                raw_id=f"tushare-bars-{code}-{period}-{start}-{end}",
                errors=["TushareProvider currently maps only daily bars into the unified schema."],
            )
        try:
            payload = self._call(
                "daily",
                {
                    "ts_code": self._ts_code(code),
                    "start_date": start.strftime("%Y%m%d"),
                    "end_date": end.strftime("%Y%m%d"),
                },
                "trade_date,open,high,low,close,vol,amount",
                ctx,
            )
            rows = sorted(
                [row for item in payload if (row := self._bar_row(item))],
                key=lambda item: item.observed_at,
            )
            return BarResult(
                status=DataStatus.OK if rows else DataStatus.NO_DATA,
                data=rows,
                source=self._source,
                observed_at=rows[-1].observed_at if rows else None,
                fetched_at=fetched_at,
                raw_id=f"tushare-daily-{code}-{start}-{end}",
            )
        except Exception as exc:
            return self._error(BarResult, f"daily-{code}-{start}-{end}", exc, fetched_at)

    def fetch_market_snapshot(
        self,
        trade_date: date,
        ctx: ProviderContext | None = None,
    ) -> MarketSnapshotResult:
        fetched_at = datetime.now(_UTC)
        if error := self._missing_token_error():
            return MarketSnapshotResult(
                status=DataStatus.UPSTREAM_ERROR,
                source=self._source,
                fetched_at=fetched_at,
                errors=[error],
            )
        try:
            limit_rows = self._call(
                "limit_list_d",
                {"trade_date": trade_date.strftime("%Y%m%d")},
                "ts_code,name,limit_type,limit_times",
                ctx,
            )
            limit_up = [
                item
                for item in limit_rows
                if str(item.get("limit_type") or "").upper() in {"U", "1", "涨停"}
            ]
            limit_down = [
                item
                for item in limit_rows
                if str(item.get("limit_type") or "").upper() in {"D", "-1", "跌停"}
            ]
            max_streak = max((self._int(item.get("limit_times")) for item in limit_up), default=0)
            row = MarketSnapshotRow(
                trade_date=trade_date,
                limit_up_count=len(limit_up),
                limit_down_count=len(limit_down),
                broken_board_count=0,
                max_streak=max_streak,
            )
            return MarketSnapshotResult(
                status=DataStatus.OK,
                data=[row],
                source=self._source,
                observed_at=datetime.combine(trade_date, datetime.min.time()).replace(tzinfo=_UTC),
                fetched_at=fetched_at,
                raw_id=f"tushare-limit_list_d-{trade_date}",
            )
        except Exception as exc:
            return self._error(MarketSnapshotResult, f"limit_list_d-{trade_date}", exc, fetched_at)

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
            raw_id=f"tushare-events-{event_type}-{start}-{end}",
            errors=["Tushare event APIs are not mapped into the unified event schema yet."],
        )

    def _call(
        self,
        api_name: str,
        params: dict[str, Any],
        fields: str,
        ctx: ProviderContext | None = None,
    ) -> list[dict[str, Any]]:
        timeout = max(5, int(ctx.timeout_seconds if ctx else 30))
        max_retries = max(0, int(ctx.max_retries if ctx else 2))
        body = json.dumps(
            {
                "api_name": api_name,
                "token": self._token,
                "params": params,
                "fields": fields,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        request = urllib.request.Request(
            self._endpoint,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        last_error: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                return self._parse_payload(api_name, payload)
            except Exception as exc:
                last_error = exc
                if attempt < max_retries:
                    time.sleep(0.8 * (attempt + 1))
        if last_error is not None:
            raise last_error
        return []

    def _parse_payload(self, api_name: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
        code = payload.get("code")
        if code != 0:
            raise RuntimeError(f"Tushare {api_name} failed: {payload.get('msg') or code}")
        data = payload.get("data") or {}
        fields = data.get("fields") or []
        items = data.get("items") or []
        return [dict(zip(fields, item, strict=False)) for item in items]

    def _bar_row(self, item: dict[str, Any]) -> BarRow | None:
        observed = self._to_datetime(item.get("trade_date"))
        if observed is None:
            return None
        return BarRow(
            observed_at=observed,
            open=self._decimal(item.get("open")),
            high=self._decimal(item.get("high")),
            low=self._decimal(item.get("low")),
            close=self._decimal(item.get("close")),
            volume=self._decimal(item.get("vol")) * Decimal("100"),
            amount=self._decimal(item.get("amount")) * Decimal("1000"),
        )

    def _missing_token_error(self) -> str:
        return "TRADE_WORKBENCH_TUSHARE_TOKEN is not configured." if not self._token.strip() else ""

    def _ts_code(self, code: str) -> str:
        normalized = str(code).strip().upper()
        if "." in normalized:
            return normalized
        symbol = normalized.zfill(6)
        suffix = "SH" if symbol.startswith(("6", "9")) else "SZ"
        return f"{symbol}.{suffix}"

    def _exchange(self, ts_code_or_exchange: str, code: str) -> str:
        text = ts_code_or_exchange.upper()
        if text.endswith(".SH") or text in {"SSE", "SH"} or code.startswith(("6", "9")):
            return "SSE"
        return "SZSE"

    def _calendar_exchange(self, exchange: str | None) -> str:
        value = (exchange or "SSE").upper()
        if value in {"SZSE", "SZ"}:
            return "SZSE"
        return "SSE"

    def _board(self, code: str, market: str) -> str:
        if code.startswith("688") or "科创" in market:
            return "star"
        if code.startswith(("300", "301")) or "创业" in market:
            return "chinext"
        if code.startswith(("8", "4", "920")) or "北交" in market:
            return "bse"
        return "main"

    def _to_date(self, value: Any) -> date | None:
        parsed = self._to_datetime(value)
        return parsed.date() if parsed else None

    def _to_datetime(self, value: Any) -> datetime | None:
        if isinstance(value, datetime):
            return value if value.tzinfo else value.replace(tzinfo=_UTC)
        if isinstance(value, date):
            return datetime.combine(value, datetime.min.time()).replace(tzinfo=_UTC)
        text = str(value or "").strip()
        if not text:
            return None
        for fmt in ("%Y%m%d", "%Y-%m-%d"):
            try:
                return datetime.strptime(text, fmt).replace(tzinfo=_UTC)
            except ValueError:
                pass
        return None

    def _decimal(self, value: Any) -> Decimal:
        try:
            return Decimal(str(value).replace(",", ""))
        except Exception:
            return Decimal("0")

    def _int(self, value: Any) -> int:
        try:
            return int(self._decimal(value))
        except Exception:
            return 0

    def _error(
        self, result_type: type[Any], raw_id: str, exc: Exception, fetched_at: datetime
    ) -> Any:
        status = (
            DataStatus.RATE_LIMITED
            if "limit" in str(exc).lower() or "积分" in str(exc)
            else DataStatus.UPSTREAM_ERROR
        )
        return result_type(
            status=status,
            source=self._source,
            fetched_at=fetched_at,
            raw_id=raw_id,
            errors=[str(exc)[:500]],
        )
