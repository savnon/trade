from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from trade_workbench.domain.models import Bar, Exchange, Security


def test_old_duck_head_scan_returns_matching_stock(
    client: TestClient,
    db_session: Session,
) -> None:
    security = Security(
        code="600999",
        name="形态样本",
        exchange=Exchange.SHANGHAI,
        board="main",
        sector="测试板块",
        source="test",
        observed_at=datetime(2026, 7, 24, tzinfo=UTC),
        created_at=datetime(2026, 7, 24, tzinfo=UTC),
    )
    db_session.add(security)
    db_session.flush()

    start = date(2026, 3, 1)
    closes: list[float] = []
    for index in range(100):
        if index < 40:
            close = 10 + index * 0.05
        elif index < 56:
            close = 12 + (index - 40) * 0.42
        elif index < 78:
            close = 18.3 - (index - 56) * 0.13
        else:
            close = 15.4 + (index - 78) * 0.1
        closes.append(close)

    for index, close in enumerate(closes):
        volume = Decimal("32000" if 48 <= index <= 56 else "12000")
        if index >= 95:
            volume = Decimal("28000")
        db_session.add(
            Bar(
                security_id=security.id,
                period="daily",
                observed_at=datetime.combine(start + timedelta(days=index), datetime.min.time())
                .replace(tzinfo=UTC),
                open=Decimal(str(round(close * 0.99, 4))),
                high=Decimal(str(round(close * 1.015, 4))),
                low=Decimal(str(round(close * 0.985, 4))),
                close=Decimal(str(round(close, 4))),
                volume=volume,
                amount=Decimal("100000000"),
                source="test",
            )
        )
    db_session.commit()

    response = client.get(
        "/api/v1/market/patterns/old-duck-head",
        params={"trade_date": "2026-06-08", "limit": 10},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload
    assert payload[0]["security_code"] == "600999"
    assert payload[0]["score"] > 0
