from collections.abc import Generator
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from trade_workbench.db.base import Base
from trade_workbench.db.session import create_database_engine, get_session
from trade_workbench.domain.models import Exchange, MarketEmotion, MarketSnapshot, Security
from trade_workbench.main import app


@pytest.fixture
def test_engine(tmp_path: pytest.TempPathFactory) -> Generator[Engine]:
    engine = create_database_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(test_engine: Engine) -> Generator[Session]:
    session_factory = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    with session_factory() as session:
        yield session


@pytest.fixture
def session(db_session: Session) -> Generator[Session]:
    """`db_session` 的别名，方便在没有 FastAPI 依赖的场景下使用。"""
    yield db_session


@pytest.fixture
def client(test_engine: Engine) -> Generator[TestClient]:
    session_factory = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)

    def override_session() -> Generator[Session]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def seeded_market(db_session: Session) -> None:
    observed_at = datetime(2026, 7, 21, 15, 30, tzinfo=UTC)
    db_session.add(
        Security(
            code="600000",
            name="浦发银行",
            exchange=Exchange.SHANGHAI,
            board="main",
            source="test-provider",
            observed_at=observed_at,
            created_at=observed_at,
        )
    )
    db_session.add(
        MarketSnapshot(
            trade_date=date(2026, 7, 21),
            limit_up_count=42,
            limit_down_count=8,
            broken_board_count=19,
            max_streak=5,
            emotion=MarketEmotion.REPAIR,
            source="test-provider",
            observed_at=observed_at,
        )
    )
    db_session.commit()
