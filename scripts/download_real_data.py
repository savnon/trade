from __future__ import annotations

import argparse
from datetime import UTC, date, datetime, timedelta

from trade_workbench.db.session import SessionLocal
from trade_workbench.domain.models import DownloadDataKind
from trade_workbench.services.data_download import DataDownloadService


def main() -> None:
    parser = argparse.ArgumentParser(description="Download real A-share market data.")
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--kind", choices=["securities", "calendar", "bars", "snapshots", "all"], default="all")
    parser.add_argument("--period", default="daily")
    parser.add_argument("--codes", default="", help="Comma separated codes. Empty means all local securities.")
    parser.add_argument("--force-refresh", action="store_true")
    args = parser.parse_args()

    end = args.end or datetime.now(UTC).date()
    start = args.start or (end - timedelta(days=365))
    codes = [code.strip() for code in args.codes.split(",") if code.strip()]

    with SessionLocal() as session:
        service = DataDownloadService(session)
        task = service.create_task(
            name=f"AkShare real {args.kind} {start}..{end}",
            provider_name="akshare",
            data_kind=DownloadDataKind(args.kind),
            period=args.period,
            start_date=start,
            end_date=end,
            recent_year=False,
            codes=codes,
            incremental=True,
            resume_enabled=True,
            force_refresh=args.force_refresh,
        )
        print({"task_id": task.id, "status": task.status, "start": str(start), "end": str(end), "codes": len(codes)})
        task = service.run_task(task.id)
        print(
            {
                "task_id": task.id,
                "status": task.status,
                "total_items": task.total_items,
                "completed_items": task.completed_items,
                "failed_items": task.failed_items,
                "total_rows": task.total_rows,
                "upserted_rows": task.upserted_rows,
                "skipped_rows": task.skipped_rows,
                "errors_json": task.errors_json,
            }
        )


if __name__ == "__main__":
    main()
