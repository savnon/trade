"""数据采集编排服务。

DESIGN.md 4.2：建立每日采集任务、补采任务和数据质量报告。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    Bar,
    Exchange,
    IngestTaskLog,
    MarketEmotion,
    MarketSnapshot,
    Security,
    SecurityStatus,
    TaskStatus,
    TradingCalendar,
)
from trade_workbench.providers.base import DataStatus, Provider

logger = logging.getLogger(__name__)
_UTC = UTC


@dataclass
class IngestReport:
    """单次采集结果报告。"""

    task: str
    started_at: datetime = field(default_factory=lambda: datetime.now(_UTC))
    finished_at: datetime | None = None
    total: int = 0
    upserted: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)
    provider_status: DataStatus = DataStatus.OK

    @property
    def ok(self) -> bool:
        return not self.errors and self.provider_status != DataStatus.UPSTREAM_ERROR


class IngestService:
    """编排 Provider → 数据库 的采集流程。

    每次采集产生 IngestReport，记录数量、错误和 Provider 状态。
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    # ---- 证券主数据 ----

    def ingest_securities(self, provider: Provider) -> IngestReport:
        report = IngestReport(task="securities")
        result = provider.fetch_securities()
        report.provider_status = result.status

        for info in result.data:
            report.total += 1
            existing = self.session.scalar(select(Security).where(Security.code == info.code))
            if existing is not None:
                # 幂等更新
                existing.name = info.name
                existing.status = SecurityStatus(info.status)
                existing.board = info.board
                existing.sector = info.sector
                existing.is_risk_warning = info.is_risk_warning
                existing.source = result.source
                existing.observed_at = result.observed_at or result.fetched_at or datetime.now(_UTC)
                report.skipped += 1
                continue

            is_sse = info.exchange.upper() in ("SSE", "SHANGHAI")
            exchange = Exchange.SHANGHAI if is_sse else Exchange.SHENZHEN
            self.session.add(
                Security(
                    code=info.code,
                    name=info.name,
                    exchange=exchange,
                    board=info.board,
                    sector=info.sector,
                    status=SecurityStatus(info.status),
                    listed_on=info.listed_on,
                    is_risk_warning=info.is_risk_warning,
                    source=result.source,
                    observed_at=result.observed_at or result.fetched_at or datetime.now(_UTC),
                    created_at=datetime.now(_UTC),
                )
            )
            report.upserted += 1

        self.session.commit()
        report.finished_at = datetime.now(_UTC)
        if result.status == DataStatus.UPSTREAM_ERROR:
            report.errors.extend(result.errors)
        logger.info("securities ingest: %d upserted, %d skipped", report.upserted, report.skipped)
        return report

    # ---- 交易日历 ----

    def ingest_trading_calendar(
        self,
        provider: Provider,
        start: date,
        end: date,
    ) -> IngestReport:
        report = IngestReport(task="trading_calendar")
        result = provider.fetch_trading_calendar(start, end)
        report.provider_status = result.status

        observed_at = result.observed_at or result.fetched_at or datetime.now(_UTC)

        for trade_date in result.data:
            report.total += 1
            existing = self.session.get(TradingCalendar, (trade_date, Exchange.SHANGHAI))
            if existing is not None:
                existing.source = result.source
                existing.observed_at = observed_at
                report.skipped += 1
                continue

            for exchange in (Exchange.SHANGHAI, Exchange.SHENZHEN):
                self.session.add(
                    TradingCalendar(
                        trade_date=trade_date,
                        exchange=exchange,
                        is_open=True,
                        rule_version="provider-calendar-v1",
                        source=result.source,
                        observed_at=observed_at,
                    )
                )
            report.upserted += 1

        self.session.commit()
        report.finished_at = datetime.now(_UTC)
        if result.status == DataStatus.UPSTREAM_ERROR:
            report.errors.extend(result.errors)
        logger.info("calendar ingest %s → %s: %d days", start, end, report.upserted)
        return report

    # ---- K 线 ----

    def ingest_bars(
        self,
        provider: Provider,
        code: str,
        start: date,
        end: date,
        period: str = "daily",
    ) -> IngestReport:
        report = IngestReport(task=f"bars/{code}")
        from trade_workbench.repositories.market import MarketRepository

        security = MarketRepository(self.session).get_security(code)
        if security is None:
            report.errors.append(f"证券 {code} 未注册，请先运行 securities ingest")
            report.finished_at = datetime.now(_UTC)
            return report

        result = provider.fetch_bars(code, start, end, period=period)
        report.provider_status = result.status

        for row in result.data:
            report.total += 1
            existing = self.session.scalar(
                select(Bar).where(
                    Bar.security_id == security.id,
                    Bar.period == period,
                    Bar.observed_at == row.observed_at,
                )
            )
            if existing is not None:
                existing.open = row.open
                existing.high = row.high
                existing.low = row.low
                existing.close = row.close
                existing.volume = row.volume
                existing.amount = row.amount
                existing.source = result.source
                report.skipped += 1
                continue

            self.session.add(
                Bar(
                    security_id=security.id,
                    period=period,
                    observed_at=row.observed_at,
                    open=row.open,
                    high=row.high,
                    low=row.low,
                    close=row.close,
                    volume=row.volume,
                    amount=row.amount,
                    source=result.source,
                )
            )
            report.upserted += 1

        self.session.commit()
        report.finished_at = datetime.now(_UTC)
        if result.status != DataStatus.OK:
            report.errors.extend(result.errors)
        return report

    # ---- 批量 bars ----

    def ingest_bars_batch(
        self,
        provider: Provider,
        codes: list[str],
        start: date,
        end: date,
        period: str = "daily",
    ) -> list[IngestReport]:
        reports: list[IngestReport] = []
        for code in codes:
            reports.append(self.ingest_bars(provider, code, start, end, period=period))
        return reports

    # ---- 市场快照 ----

    def ingest_market_snapshot(
        self,
        provider: Provider,
        trade_date: date,
    ) -> IngestReport:
        report = IngestReport(task=f"market_snapshot/{trade_date}")
        result = provider.fetch_market_snapshot(trade_date)
        report.provider_status = result.status

        observed_at = result.observed_at or result.fetched_at or datetime.now(_UTC)

        for row in result.data:
            report.total += 1
            existing = self.session.get(MarketSnapshot, row.trade_date)
            if existing is not None:
                existing.limit_up_count = row.limit_up_count
                existing.limit_down_count = row.limit_down_count
                existing.broken_board_count = row.broken_board_count
                existing.max_streak = row.max_streak
                existing.source = result.source
                existing.observed_at = observed_at
                report.skipped += 1
                continue

            self.session.add(
                MarketSnapshot(
                    trade_date=row.trade_date,
                    limit_up_count=row.limit_up_count,
                    limit_down_count=row.limit_down_count,
                    broken_board_count=row.broken_board_count,
                    max_streak=row.max_streak,
                    emotion=MarketEmotion.UNKNOWN,
                    source=result.source,
                    observed_at=observed_at,
                )
            )
            report.upserted += 1

        self.session.commit()
        report.finished_at = datetime.now(_UTC)
        if result.status != DataStatus.OK:
            report.errors.extend(result.errors)
        return report

    # ---- 全量种子 ----

    def seed_all(
        self,
        provider: Provider,
        start: date,
        end: date,
    ) -> dict[str, IngestReport]:
        """一次跑通证券、日历、K线和快照的完整采集。"""
        reports: dict[str, IngestReport] = {}

        # 1. 证券列表
        reports["securities"] = self.ingest_securities(provider)

        # 2. 交易日历
        reports["calendar"] = self.ingest_trading_calendar(provider, start, end)

        # 3. 只对已入库证券拉 K 线
        codes = [s.code for s in self.session.scalars(select(Security)).all()]
        bar_reports = self.ingest_bars_batch(provider, codes, start, end, period="daily")
        reports["bars"] = IngestReport(task="bars/batch")
        reports["bars"].total = sum(r.total for r in bar_reports)
        reports["bars"].upserted = sum(r.upserted for r in bar_reports)
        reports["bars"].skipped = sum(r.skipped for r in bar_reports)
        reports["bars"].errors = [e for r in bar_reports for e in r.errors]
        reports["bars"].finished_at = datetime.now(_UTC)

        # 4. 所有交易日快照
        snapshot_total = 0
        snapshot_upserted = 0
        cursor = start
        while cursor <= end:
            snap_report = self.ingest_market_snapshot(provider, cursor)
            snapshot_total += snap_report.total
            snapshot_upserted += snap_report.upserted
            cursor += timedelta(days=1)

        reports["snapshots"] = IngestReport(
            task="snapshots/batch",
            total=snapshot_total,
            upserted=snapshot_upserted,
        )
        reports["snapshots"].finished_at = datetime.now(_UTC)

        # 持久化任务日志
        self.log_all(reports, provider)

        return reports

    # ---- 任务日志 ----

    def _log_task(self, report: IngestReport, provider: Provider) -> IngestTaskLog:
        """将 IngestReport 持久化为 IngestTaskLog。"""
        status = TaskStatus.SUCCESS if report.ok else TaskStatus.FAILED
        log = IngestTaskLog(
            task_type=report.task,
            provider_name=provider.name,
            status=status,
            total=report.total,
            upserted=report.upserted,
            skipped=report.skipped,
            errors_json=json.dumps(report.errors),
            started_at=report.started_at,
            finished_at=report.finished_at or datetime.now(_UTC),
        )
        self.session.add(log)
        self.session.commit()
        logger.info(
            "task log: %s %s (%d/%d/%d)",
            report.task, status.value,
            report.upserted, report.skipped, report.total,
        )
        return log

    def log_all(self, reports: dict[str, IngestReport], provider: Provider) -> list[IngestTaskLog]:
        """批量持久化采集报告。"""
        logs: list[IngestTaskLog] = []
        for report in reports.values():
            logs.append(self._log_task(report, provider))
        return logs
