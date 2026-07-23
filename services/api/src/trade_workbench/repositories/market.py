from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from trade_workbench.domain.models import MarketSnapshot, Security


class MarketRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_securities(self, *, limit: int = 100, offset: int = 0) -> list[Security]:
        statement = select(Security).order_by(Security.code).offset(offset).limit(limit)
        return list(self.session.scalars(statement))

    def get_security(self, code: str) -> Security | None:
        return self.session.scalar(select(Security).where(Security.code == code))

    def get_market_snapshot(self, trade_date: date) -> MarketSnapshot | None:
        return self.session.get(MarketSnapshot, trade_date)
