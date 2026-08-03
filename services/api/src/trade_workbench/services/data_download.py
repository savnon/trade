from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    Bar,
    DataDownloadTask,
    DataDownloadTaskLog,
    DownloadDataKind,
    DownloadTaskStatus,
    MarketSnapshot,
    Security,
)
from trade_workbench.ingest.service import IngestService
from trade_workbench.providers.akshare import AkShareProvider
from trade_workbench.providers.base import Provider
from trade_workbench.providers.tushare import TushareProvider

_UTC = UTC


class DataDownloadError(ValueError):
    pass


@dataclass
class CoverageRow:
    security_code: str
    security_name: str
    period: str
    first_bar: datetime | None
    last_bar: datetime | None
    rows: int


class ProviderFactory:
    """Provider factory with real-source extension points.

    The reference projects use AkShare/efinance/Tushare/TDX with local caching and fallback.
    This project keeps one Provider abstraction; akshare and tushare are active sources,
    while efinance/tdx names are reserved for future concrete Provider classes.
    """

    def create(self, name: str) -> Provider:
        normalized = name.lower().strip()
        if normalized in {"akshare", "ak"}:
            return AkShareProvider()
        if normalized in {"tushare", "ts"}:
            return TushareProvider()
        raise DataDownloadError(
            f"Data provider {name} is not configured; available providers: akshare, tushare."
        )


class DataDownloadService:
    def __init__(
        self,
        session: Session,
        provider_factory: ProviderFactory | None = None,
    ) -> None:
        self.session = session
        self.provider_factory = provider_factory or ProviderFactory()

    def create_task(
        self,
        name: str,
        provider_name: str,
        data_kind: DownloadDataKind,
        period: str,
        start_date: date | None,
        end_date: date | None,
        recent_year: bool,
        codes: list[str],
        incremental: bool,
        resume_enabled: bool,
        force_refresh: bool,
    ) -> DataDownloadTask:
        today = datetime.now(_UTC).date()
        final_end = end_date or today
        final_start = start_date or (final_end - timedelta(days=365) if recent_year else final_end)
        if final_end < final_start:
            raise DataDownloadError("End date cannot be earlier than start date.")

        now = datetime.now(_UTC)
        task = DataDownloadTask(
            name=name,
            provider_name=provider_name,
            data_kind=data_kind,
            period=period,
            start_date=final_start,
            end_date=final_end,
            incremental=incremental,
            resume_enabled=resume_enabled,
            force_refresh=force_refresh,
            status=DownloadTaskStatus.PENDING,
            options_json=json.dumps({"codes": codes}, ensure_ascii=False),
            created_at=now,
            updated_at=now,
        )
        self.session.add(task)
        self.session.commit()
        self.session.refresh(task)
        return task

    def run_task(self, task_id: int) -> DataDownloadTask:
        task = self._require_task(task_id)
        provider = self.provider_factory.create(task.provider_name)
        ingest = IngestService(self.session)

        task.status = DownloadTaskStatus.RUNNING
        task.started_at = task.started_at or datetime.now(_UTC)
        task.updated_at = datetime.now(_UTC)
        self.session.commit()
        self._log(task, "info", "task", "Task started.")

        errors: list[str] = self._json_list(task.errors_json)
        try:
            self._raise_if_cancelled(task)
            if task.data_kind in {DownloadDataKind.SECURITIES, DownloadDataKind.ALL}:
                task.current_item = "securities"
                report = ingest.ingest_securities(provider)
                self._apply_report(
                    task,
                    report.total,
                    report.upserted,
                    report.skipped,
                    report.errors,
                )
                self._log_report(task, "securities", "Securities downloaded.", report)

            self._raise_if_cancelled(task)
            if task.data_kind in {DownloadDataKind.CALENDAR, DownloadDataKind.ALL}:
                task.current_item = "calendar"
                report = ingest.ingest_trading_calendar(provider, task.start_date, task.end_date)
                self._apply_report(
                    task,
                    report.total,
                    report.upserted,
                    report.skipped,
                    report.errors,
                )
                self._log_report(task, "calendar", "Trading calendar downloaded.", report)

            self._raise_if_cancelled(task)
            if task.data_kind in {DownloadDataKind.BARS, DownloadDataKind.ALL}:
                self._download_bars(task, provider)

            self._raise_if_cancelled(task)
            if task.data_kind in {DownloadDataKind.SNAPSHOTS, DownloadDataKind.ALL}:
                self._download_snapshots(task, ingest, provider)

            errors = self._json_list(task.errors_json)
            task.status = DownloadTaskStatus.SUCCESS if not errors else DownloadTaskStatus.FAILED
            self._log(task, "info", "task", f"Task finished with status {task.status.value}.")
        except DataDownloadError as exc:
            if task.status != DownloadTaskStatus.CANCELLED:
                errors.append(str(exc))
                task.failed_items += 1
                task.status = DownloadTaskStatus.FAILED
                self._log(task, "error", task.current_item, "Task failed.", error=str(exc))
        except Exception as exc:
            errors.append(str(exc))
            task.failed_items += 1
            task.status = DownloadTaskStatus.FAILED
            self._log(task, "error", task.current_item, "Task failed.", error=str(exc))
        finally:
            task.errors_json = json.dumps(errors, ensure_ascii=False)
            task.current_item = None
            task.finished_at = datetime.now(_UTC)
            task.updated_at = task.finished_at
            self.session.commit()
            self.session.refresh(task)
        return task

    def resume_task(self, task_id: int) -> DataDownloadTask:
        task = self._require_task(task_id)
        if not task.resume_enabled:
            raise DataDownloadError("Resume is not enabled for this task.")
        task.status = DownloadTaskStatus.PENDING
        task.finished_at = None
        task.updated_at = datetime.now(_UTC)
        self.session.commit()
        return self.run_task(task.id)

    def retry_failed_task(self, task_id: int) -> DataDownloadTask:
        task = self._require_task(task_id)
        checkpoint = self._json_dict(task.checkpoint_json)
        retry_codes = self._retry_codes(task, checkpoint)
        if not retry_codes:
            raise DataDownloadError("No failed items to retry.")
        options = self._json_dict(task.options_json)
        options["codes"] = retry_codes
        task.options_json = json.dumps(options, ensure_ascii=False)
        checkpoint["failed_codes"] = []
        checkpoint["retry_from_task"] = task.id
        task.checkpoint_json = json.dumps(checkpoint, ensure_ascii=False)
        task.status = DownloadTaskStatus.PENDING
        task.total_items = 0
        task.completed_items = 0
        task.total_rows = 0
        task.upserted_rows = 0
        task.skipped_rows = 0
        task.failed_items = 0
        task.errors_json = "[]"
        task.finished_at = None
        task.updated_at = datetime.now(_UTC)
        self.session.commit()
        self._log(task, "info", "task", f"Retrying {len(retry_codes)} failed items.")
        return self.run_task(task.id)

    def cancel_task(self, task_id: int) -> DataDownloadTask:
        task = self._require_task(task_id)
        if task.status not in {DownloadTaskStatus.RUNNING, DownloadTaskStatus.PENDING}:
            return task
        task.status = DownloadTaskStatus.CANCELLED
        task.current_item = None
        task.finished_at = datetime.now(_UTC)
        task.updated_at = task.finished_at
        self.session.commit()
        self._log(task, "warning", "task", "Task cancellation requested.")
        self.session.refresh(task)
        return task

    def delete_task(self, task_id: int) -> None:
        task = self._require_task(task_id)
        if task.status == DownloadTaskStatus.RUNNING:
            raise DataDownloadError("Cannot delete a running task. Stop it first.")
        self.session.execute(
            delete(DataDownloadTaskLog).where(DataDownloadTaskLog.task_id == task_id)
        )
        self.session.delete(task)
        self.session.commit()

    def list_tasks(self, limit: int = 100) -> list[DataDownloadTask]:
        statement = (
            select(DataDownloadTask)
            .order_by(DataDownloadTask.created_at.desc(), DataDownloadTask.id.desc())
            .limit(limit)
        )
        return list(self.session.scalars(statement))

    def get_task(self, task_id: int) -> DataDownloadTask | None:
        return self.session.get(DataDownloadTask, task_id)

    def list_logs(self, task_id: int, limit: int = 300) -> list[DataDownloadTaskLog]:
        statement = (
            select(DataDownloadTaskLog)
            .where(DataDownloadTaskLog.task_id == task_id)
            .order_by(DataDownloadTaskLog.id.desc())
            .limit(limit)
        )
        return list(self.session.scalars(statement))

    def coverage(self, period: str = "daily", limit: int = 200) -> list[CoverageRow]:
        statement = (
            select(
                Security.code,
                Security.name,
                Bar.period,
                func.min(Bar.observed_at),
                func.max(Bar.observed_at),
                func.count(Bar.id),
            )
            .join(Bar, Bar.security_id == Security.id)
            .where(Bar.period == period)
            .group_by(Security.code, Security.name, Bar.period)
            .order_by(Security.code.asc())
            .limit(limit)
        )
        return [
            CoverageRow(
                security_code=code,
                security_name=name,
                period=row_period,
                first_bar=first_bar,
                last_bar=last_bar,
                rows=int(rows),
            )
            for code, name, row_period, first_bar, last_bar, rows in self.session.execute(statement)
        ]

    def _download_bars(self, task: DataDownloadTask, provider: Provider) -> None:
        codes = self._task_codes(task)
        if not codes:
            codes = [
                item.code for item in self.session.scalars(select(Security).order_by(Security.code))
            ]
        if not codes:
            report = IngestService(self.session).ingest_securities(provider)
            self._apply_report(
                task,
                report.total,
                report.upserted,
                report.skipped,
                report.errors,
            )
            codes = [
                item.code for item in self.session.scalars(select(Security).order_by(Security.code))
            ]
        else:
            missing = [
                code
                for code in codes
                if self.session.scalar(select(Security).where(Security.code == code)) is None
            ]
            if missing:
                report = IngestService(self.session).ingest_securities(provider)
                self._apply_report(
                    task,
                    report.total,
                    report.upserted,
                    report.skipped,
                    report.errors,
                )

        checkpoint = self._json_dict(task.checkpoint_json)
        done_codes = set(checkpoint.get("done_codes", [])) if task.resume_enabled else set()
        task.total_items = max(task.total_items, len(codes))
        self.session.commit()

        ingest = IngestService(self.session)
        for code in codes:
            self._raise_if_cancelled(task)
            if code in done_codes and task.resume_enabled:
                continue
            task.current_item = code
            start = self._incremental_start(code, task)
            if start > task.end_date:
                task.completed_items += 1
                done_codes.add(code)
                self._save_checkpoint(task, done_codes)
                self._log(task, "info", code, "Already up to date.")
                continue

            report = ingest.ingest_bars(provider, code, start, task.end_date, period=task.period)
            self._apply_report(
                task,
                report.total,
                report.upserted,
                report.skipped,
                report.errors,
            )
            if report.errors:
                task.failed_items += 1
                self._add_failed_code(task, code)
                self._log_report(task, code, "Bar download failed.", report, level="error")
            else:
                task.completed_items += 1
                done_codes.add(code)
                self._remove_failed_code(task, code)
                self._log_report(task, code, "Bar download completed.", report)
            self._save_checkpoint(task, done_codes)

    def _download_snapshots(
        self,
        task: DataDownloadTask,
        ingest: IngestService,
        provider: Provider,
    ) -> None:
        cursor = task.start_date
        total_days = (task.end_date - task.start_date).days + 1
        task.total_items = max(task.total_items, total_days)
        checkpoint = self._json_dict(task.checkpoint_json)
        done_dates = set(checkpoint.get("done_dates", [])) if task.resume_enabled else set()

        while cursor <= task.end_date:
            self._raise_if_cancelled(task)
            text = cursor.isoformat()
            if text in done_dates:
                cursor += timedelta(days=1)
                continue
            task.current_item = f"snapshot/{text}"
            has_snapshot = self.session.get(MarketSnapshot, cursor) is not None
            if task.incremental and not task.force_refresh and has_snapshot:
                task.skipped_rows += 1
                self._log(task, "info", f"snapshot/{text}", "Snapshot already exists.", skipped=1)
            else:
                report = ingest.ingest_market_snapshot(provider, cursor)
                self._apply_report(
                    task,
                    report.total,
                    report.upserted,
                    report.skipped,
                    report.errors,
                )
                self._log_report(task, f"snapshot/{text}", "Snapshot downloaded.", report)
            task.completed_items += 1
            done_dates.add(text)
            checkpoint["done_dates"] = sorted(done_dates)
            task.checkpoint_json = json.dumps(checkpoint, ensure_ascii=False)
            task.updated_at = datetime.now(_UTC)
            self.session.commit()
            cursor += timedelta(days=1)

    def _incremental_start(self, code: str, task: DataDownloadTask) -> date:
        if not task.incremental or task.force_refresh:
            return task.start_date
        security = self.session.scalar(select(Security).where(Security.code == code))
        if security is None:
            return task.start_date
        last_bar = self.session.scalar(
            select(func.max(Bar.observed_at)).where(
                Bar.security_id == security.id,
                Bar.period == task.period,
            )
        )
        if last_bar is None:
            return task.start_date
        return max(task.start_date, last_bar.date() + timedelta(days=1))

    def _apply_report(
        self,
        task: DataDownloadTask,
        total: int,
        upserted: int,
        skipped: int,
        errors: list[str],
    ) -> None:
        task.total_rows += total
        task.upserted_rows += upserted
        task.skipped_rows += skipped
        current_errors = self._json_list(task.errors_json)
        current_errors.extend(errors)
        task.errors_json = json.dumps(current_errors[-100:], ensure_ascii=False)
        task.updated_at = datetime.now(_UTC)
        self.session.commit()

    def _raise_if_cancelled(self, task: DataDownloadTask) -> None:
        self.session.refresh(task)
        if task.status == DownloadTaskStatus.CANCELLED:
            raise DataDownloadError("Task cancelled.")

    def _save_checkpoint(self, task: DataDownloadTask, done_codes: set[str]) -> None:
        checkpoint = self._json_dict(task.checkpoint_json)
        checkpoint["done_codes"] = sorted(done_codes)
        checkpoint["current_item"] = task.current_item
        checkpoint["updated_at"] = datetime.now(_UTC).isoformat()
        task.checkpoint_json = json.dumps(checkpoint, ensure_ascii=False)
        task.updated_at = datetime.now(_UTC)
        self.session.commit()

    def _add_failed_code(self, task: DataDownloadTask, code: str) -> None:
        checkpoint = self._json_dict(task.checkpoint_json)
        failed_codes = set(str(item) for item in checkpoint.get("failed_codes", []))
        failed_codes.add(code)
        checkpoint["failed_codes"] = sorted(failed_codes)
        task.checkpoint_json = json.dumps(checkpoint, ensure_ascii=False)
        self.session.commit()

    def _remove_failed_code(self, task: DataDownloadTask, code: str) -> None:
        checkpoint = self._json_dict(task.checkpoint_json)
        failed_codes = set(str(item) for item in checkpoint.get("failed_codes", []))
        if code in failed_codes:
            failed_codes.remove(code)
            checkpoint["failed_codes"] = sorted(failed_codes)
            task.checkpoint_json = json.dumps(checkpoint, ensure_ascii=False)
            self.session.commit()

    def _log_report(
        self,
        task: DataDownloadTask,
        item: str,
        message: str,
        report: object,
        level: str | None = None,
    ) -> None:
        errors = list(getattr(report, "errors", []) or [])
        self._log(
            task,
            level or ("error" if errors else "info"),
            item,
            message,
            total=int(getattr(report, "total", 0)),
            upserted=int(getattr(report, "upserted", 0)),
            skipped=int(getattr(report, "skipped", 0)),
            error="; ".join(str(error) for error in errors[:3]) or None,
        )

    def _log(
        self,
        task: DataDownloadTask,
        level: str,
        item: str | None,
        message: str,
        total: int = 0,
        upserted: int = 0,
        skipped: int = 0,
        error: str | None = None,
    ) -> None:
        self.session.add(
            DataDownloadTaskLog(
                task_id=task.id,
                level=level,
                item=item,
                message=message,
                total_rows=total,
                upserted_rows=upserted,
                skipped_rows=skipped,
                error=error,
                created_at=datetime.now(_UTC),
            )
        )
        self.session.commit()

    def _task_codes(self, task: DataDownloadTask) -> list[str]:
        return [
            str(code) for code in self._json_dict(task.options_json).get("codes", []) if str(code)
        ]

    def _retry_codes(self, task: DataDownloadTask, checkpoint: dict) -> list[str]:
        failed_codes = [str(code) for code in checkpoint.get("failed_codes", []) if str(code)]
        if failed_codes:
            return failed_codes

        done_codes = {str(code) for code in checkpoint.get("done_codes", []) if str(code)}
        task_codes = self._task_codes(task)
        if task_codes:
            return [code for code in task_codes if code not in done_codes]

        if task.data_kind not in {DownloadDataKind.BARS, DownloadDataKind.ALL}:
            return []
        return [
            code
            for code in self.session.scalars(select(Security.code).order_by(Security.code))
            if code not in done_codes
        ]

    def _require_task(self, task_id: int) -> DataDownloadTask:
        task = self.get_task(task_id)
        if task is None:
            raise DataDownloadError("Download task does not exist.")
        return task

    def _json_dict(self, value: str) -> dict:
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}

    def _json_list(self, value: str) -> list[str]:
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return []
        return [str(item) for item in parsed] if isinstance(parsed, list) else []

