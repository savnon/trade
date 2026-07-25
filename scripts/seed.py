from __future__ import annotations

import argparse
from datetime import UTC, date, datetime, timedelta

from trade_workbench.db.session import SessionLocal
from trade_workbench.ingest.service import IngestService
from trade_workbench.providers.akshare import AkShareProvider


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed local database from real AkShare data.")
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    args = parser.parse_args()

    end = args.end or datetime.now(UTC).date()
    start = args.start or (end - timedelta(days=365))
    provider = AkShareProvider()

    with SessionLocal() as session:
        service = IngestService(session)
        securities = service.ingest_securities(provider)
        calendar = service.ingest_trading_calendar(provider, start, end)

    print(
        {
            "provider": provider.name,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "securities": {
                "total": securities.total,
                "upserted": securities.upserted,
                "skipped": securities.skipped,
                "errors": securities.errors,
            },
            "calendar": {
                "total": calendar.total,
                "upserted": calendar.upserted,
                "skipped": calendar.skipped,
                "errors": calendar.errors,
            },
        }
    )


if __name__ == "__main__":
    main()
