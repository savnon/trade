"""种子数据脚本。

使用 MockProvider 填充本地开发数据库。
运行方式：python scripts/seed.py [--start YYYY-MM-DD] [--end YYYY-MM-DD]
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone

from trade_workbench.db.session import SessionLocal
from trade_workbench.ingest import IngestService
from trade_workbench.providers.mock import MockProvider


def main() -> None:
    parser = argparse.ArgumentParser(description="播种模拟市场数据到本地数据库")
    parser.add_argument(
        "--start",
        default=(datetime.now(timezone.utc) - timedelta(days=60)).strftime("%Y-%m-%d"),
        help="起始日期 (YYYY-MM-DD)，默认距今60天",
    )
    parser.add_argument(
        "--end",
        default=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        help="结束日期 (YYYY-MM-DD)，默认今天",
    )
    args = parser.parse_args()

    start = date.fromisoformat(args.start)
    end = date.fromisoformat(args.end)

    if end < start:
        print(f"错误：结束日期 {end} 不能早于起始日期 {start}")
        return

    provider = MockProvider()
    with SessionLocal() as session:
        service = IngestService(session)
        reports = service.seed_all(provider, start, end)

    print(f"种子数据完成 ({start} → {end})")
    for name, report in reports.items():
        icon = "✓" if report.ok else "✗"
        errors = f" (错误: {', '.join(report.errors)})" if report.errors else ""
        print(f"  {icon} {name}: upserted={report.upserted} skipped={report.skipped} total={report.total}{errors}")

    failed = [name for name, r in reports.items() if not r.ok]
    if failed:
        print(f"\n警告：以下任务存在错误: {', '.join(failed)}")


if __name__ == "__main__":
    main()
