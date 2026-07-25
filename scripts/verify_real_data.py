from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "services" / "api" / "storage" / "trade_workbench.db"


def main() -> None:
    end = datetime.now(UTC).date()
    start = end - timedelta(days=365)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row

    active = con.execute("select count(*) c from securities where status='ACTIVE' or status='active'").fetchone()["c"]
    if not active:
        active = con.execute("select count(*) c from securities").fetchone()["c"]

    bar_dates = con.execute(
        """
        select date(observed_at) trade_date, count(distinct security_id) securities, count(*) rows
        from bars
        where period='daily' and date(observed_at) between ? and ?
        group by date(observed_at)
        order by date(observed_at)
        """,
        (start.isoformat(), end.isoformat()),
    ).fetchall()
    sources = [dict(row) for row in con.execute("select source, count(*) rows from bars group by source")]
    bad_sources = [
        dict(row)
        for row in con.execute(
            """
            select 'bars' table_name, source, count(*) rows from bars where lower(source) like '%mock%' group by source
            union all
            select 'securities', source, count(*) from securities where lower(source) like '%mock%' group by source
            union all
            select 'trading_calendar', source, count(*) from trading_calendar where lower(source) like '%mock%' group by source
            """
        )
    ]
    invalid_bars = con.execute(
        """
        select count(*) c
        from bars
        where period='daily'
          and date(observed_at) between ? and ?
          and (open <= 0 or high <= 0 or low <= 0 or close <= 0 or high < low)
        """,
        (start.isoformat(), end.isoformat()),
    ).fetchone()["c"]
    duplicate_bars = con.execute(
        """
        select count(*) c from (
          select security_id, period, observed_at, count(*) n
          from bars
          group by security_id, period, observed_at
          having n > 1
        )
        """
    ).fetchone()["c"]

    full_days = sum(1 for row in bar_dates if row["securities"] >= max(3000, int(active * 0.8)))
    max_day = max((row["securities"] for row in bar_dates), default=0)
    min_day = min((row["securities"] for row in bar_dates), default=0)
    avg_day = round(sum(row["securities"] for row in bar_dates) / max(len(bar_dates), 1), 2)

    report = {
        "database": str(DB),
        "range": {"start": start.isoformat(), "end": end.isoformat()},
        "active_securities": active,
        "bar_sources": sources,
        "bad_mock_sources": bad_sources,
        "daily_bar_dates": len(bar_dates),
        "full_coverage_days": full_days,
        "securities_per_day": {"min": min_day, "max": max_day, "avg": avg_day},
        "invalid_bars": invalid_bars,
        "duplicate_bars": duplicate_bars,
        "passes": {
            "no_mock_sources": not bad_sources,
            "has_one_year_trade_dates": len(bar_dates) >= 240,
            "has_full_a_coverage": full_days >= 240,
            "prices_are_valid": invalid_bars == 0,
            "no_duplicate_bars": duplicate_bars == 0,
        },
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
