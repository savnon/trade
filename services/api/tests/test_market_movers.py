from datetime import UTC, datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from trade_workbench.domain.models import Bar, Exchange, Security


def test_market_movers_calculates_breadth_from_daily_bars(
    client: TestClient,
    db_session: Session,
) -> None:
    now = datetime(2026, 7, 25, tzinfo=UTC)
    security = Security(
        code="000001",
        name="Ping An Bank",
        exchange=Exchange.SHENZHEN,
        board="main",
        sector="bank",
        source="test",
        observed_at=now,
        created_at=now,
    )
    db_session.add(security)
    db_session.flush()
    db_session.add_all(
        [
            Bar(
                security_id=security.id,
                period="daily",
                observed_at=datetime(2026, 7, 23, tzinfo=UTC),
                open=Decimal("9.80"),
                high=Decimal("10.20"),
                low=Decimal("9.70"),
                close=Decimal("10.00"),
                volume=Decimal("100"),
                amount=Decimal("1000"),
                source="test",
            ),
            Bar(
                security_id=security.id,
                period="daily",
                observed_at=datetime(2026, 7, 24, tzinfo=UTC),
                open=Decimal("10.00"),
                high=Decimal("11.00"),
                low=Decimal("9.90"),
                close=Decimal("11.00"),
                volume=Decimal("120"),
                amount=Decimal("1320"),
                source="test",
            ),
        ]
    )
    db_session.commit()

    response = client.get("/api/v1/market/movers/2026-07-24?limit=5")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["up_count"] == 1
    assert payload["above_5pct_count"] == 1
    assert payload["top_gainers"][0]["security_code"] == "000001"
    assert payload["top_gainers"][0]["change_pct"] == 10
