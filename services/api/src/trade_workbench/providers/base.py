"""统一 Provider 协议。

DESIGN.md 4.1：定义统一 Provider 接口，每个返回统一状态并携带来源、
数据时间、抓取时间和原始标识。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import TypeVar

T = TypeVar("T")


class DataStatus(StrEnum):
    """Provider 数据状态。

    DESIGN.md 4.1：成功、部分成功、无数据、限频、上游错误、字段异常。
    """

    OK = "ok"
    PARTIAL = "partial"
    NO_DATA = "no_data"
    RATE_LIMITED = "rate_limited"
    UPSTREAM_ERROR = "upstream_error"
    FIELD_ERROR = "field_error"


class EventType(StrEnum):
    ANNOUNCEMENT = "announcement"
    NEWS = "news"
    REPORT = "report"


# ---- 领域数据传输对象 ----

@dataclass
class SecurityInfo:
    code: str
    name: str
    exchange: str
    board: str
    status: str
    sector: str | None = None
    listed_on: date | None = None
    is_risk_warning: bool = False


@dataclass
class BarRow:
    observed_at: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    amount: Decimal


@dataclass
class MarketSnapshotRow:
    trade_date: date
    limit_up_count: int
    limit_down_count: int
    broken_board_count: int
    max_streak: int


@dataclass
class EventRow:
    event_type: EventType
    title: str
    url: str
    published_at: datetime | None
    securities: list[str] = field(default_factory=list)
    summary: str = ""


# ---- 通用结果容器 ----

@dataclass
class ProviderResult[T]:
    status: DataStatus
    data: list[T] = field(default_factory=list)
    source: str = ""
    observed_at: datetime | None = None
    fetched_at: datetime | None = None
    raw_id: str = ""
    errors: list[str] = field(default_factory=list)


# 专用别名，保持对外接口清晰
SecurityListResult = ProviderResult[SecurityInfo]
TradingCalendarResult = ProviderResult[date]
BarResult = ProviderResult[BarRow]
MarketSnapshotResult = ProviderResult[MarketSnapshotRow]
EventResult = ProviderResult[EventRow]


@dataclass
class ProviderContext:
    """Provider 运行上下文。"""

    timeout_seconds: int = 30
    max_retries: int = 2
    provider_name: str = ""


# ---- 抽象 Provider ----

class Provider(ABC):
    """统一 Provider 抽象。

    DESIGN.md 4.1 要求：
    - 返回统一状态
    - 携带来源、数据时间、抓取时间和原始标识
    - 实现超时、有限重试、限频保护和降级
    - 字段级校验和异常值检测
    """

    def __init__(self, name: str) -> None:
        self.name = name

    # -- 基础市场数据 --

    @abstractmethod
    def fetch_securities(self, ctx: ProviderContext | None = None) -> SecurityListResult:
        """获取证券主数据列表。"""

    @abstractmethod
    def fetch_trading_calendar(
        self,
        start: date,
        end: date,
        exchange: str | None = None,
        ctx: ProviderContext | None = None,
    ) -> TradingCalendarResult:
        """获取交易日历。"""

    @abstractmethod
    def fetch_bars(
        self,
        code: str,
        start: date,
        end: date,
        period: str = "daily",
        ctx: ProviderContext | None = None,
    ) -> BarResult:
        """获取日线/分钟线行情数据。"""

    @abstractmethod
    def fetch_market_snapshot(
        self,
        trade_date: date,
        ctx: ProviderContext | None = None,
    ) -> MarketSnapshotResult:
        """获取盘后市场快照。"""

    # -- 事件数据 --

    @abstractmethod
    def fetch_events(
        self,
        event_type: EventType,
        start: date,
        end: date,
        securities: list[str] | None = None,
        ctx: ProviderContext | None = None,
    ) -> EventResult:
        """获取公告/新闻/研报事件。"""
