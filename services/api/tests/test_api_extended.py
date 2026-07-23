"""M2-M3 API 集成测试。"""

from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    Bar,
    LimitEvent,
    LimitEventType,
    MarketEmotion,
    MarketSnapshot,
    Security,
)

_UTC = UTC
_TRADE_DATE = date(2026, 7, 21)


@pytest.fixture
def full_seed(db_session: Session) -> None:
    """完整的 M2 API 测试种子数据。"""
    observed = datetime(2026, 7, 21, 15, 0, tzinfo=_UTC)
    s = Security(code="600001", name="测试龙头", exchange="SSE", board="main",
                 status="active", source="test",
                 observed_at=observed, created_at=observed)
    db_session.add(s)
    db_session.flush()

    db_session.add_all([
        Bar(security_id=s.id, period="daily",
            observed_at=datetime(2026, 7, 20, tzinfo=_UTC),
            open=950, high=1020, low=940, close=1000,
            volume=1000000, amount=1000000000, source="test"),
        Bar(security_id=s.id, period="daily",
            observed_at=datetime(2026, 7, 21, tzinfo=_UTC),
            open=1050, high=1100, low=1050, close=1100,
            volume=500000, amount=550000000, source="test"),
    ])

    db_session.add(MarketSnapshot(
        trade_date=_TRADE_DATE, limit_up_count=42, limit_down_count=8,
        broken_board_count=19, max_streak=5,
        emotion=MarketEmotion.REPAIR, source="test", observed_at=observed,
    ))

    db_session.add(LimitEvent(
        security_code="600001", security_name="测试龙头",
        trade_date=_TRADE_DATE, event_type=LimitEventType.FIRST_BOARD,
        board_count=1, source="detector", observed_at=observed,
    ))
    db_session.commit()


@pytest.fixture
def seed_for_run(full_seed: None, db_session: Session) -> None:
    """供 run_market_review 测试：删除预置事件避免唯一键冲突。"""
    db_session.execute(delete(LimitEvent))
    db_session.commit()


class TestReviewAPI:
    def test_market_review_get(self, client: TestClient, full_seed: None) -> None:
        resp = client.get(f"/api/v1/market/review/{_TRADE_DATE}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["trade_date"] == str(_TRADE_DATE)
        assert data["snapshot"] is not None
        assert len(data["limit_events"]) >= 1
        assert "emotion" in data
        assert "emotion_indicators" in data

    def test_limit_events_list(self, client: TestClient, full_seed: None) -> None:
        resp = client.get(f"/api/v1/market/limit-events/{_TRADE_DATE}")
        assert resp.status_code == 200
        events = resp.json()
        assert len(events) >= 1
        assert events[0]["security_code"] == "600001"

    def test_sectors_list(self, client: TestClient, full_seed: None) -> None:
        resp = client.get(f"/api/v1/sectors/{_TRADE_DATE}")
        assert resp.status_code == 200

    def test_run_market_review(self, client: TestClient, seed_for_run: None) -> None:
        resp = client.post(f"/api/v1/market/run-review/{_TRADE_DATE}")
        assert resp.status_code == 200
        data = resp.json()
        assert "emotion" in data

    def test_review_not_found(self, client: TestClient) -> None:
        resp = client.get("/api/v1/market/review/2020-01-01")
        assert resp.status_code == 200
        data = resp.json()
        assert data["snapshot"] is None


class TestCandidateAPI:
    def test_trigger_strategy_run(self, client: TestClient, full_seed: None) -> None:
        resp = client.post("/api/v1/strategy-runs", json={
            "strategy_type": "first_board",
            "trade_date": str(_TRADE_DATE),
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        assert data["strategy_type"] == "first_board"

    def test_list_candidates(self, client: TestClient, full_seed: None) -> None:
        # 先触发策略
        client.post("/api/v1/strategy-runs", json={
            "strategy_type": "first_board",
            "trade_date": str(_TRADE_DATE),
        })
        # 查候选
        resp = client.get(f"/api/v1/candidates/{_TRADE_DATE}")
        assert resp.status_code == 200
        candidates = resp.json()
        assert len(candidates) >= 1

    def test_filter_by_strategy(self, client: TestClient, full_seed: None) -> None:
        client.post("/api/v1/strategy-runs", json={
            "strategy_type": "first_board",
            "trade_date": str(_TRADE_DATE),
        })
        resp = client.get(
            f"/api/v1/candidates/{_TRADE_DATE}?strategy_type=first_board"
        )
        assert resp.status_code == 200

    def test_candidate_detail(self, client: TestClient, full_seed: None) -> None:
        client.post("/api/v1/strategy-runs", json={
            "strategy_type": "first_board",
            "trade_date": str(_TRADE_DATE),
        })
        candidates = client.get(f"/api/v1/candidates/{_TRADE_DATE}").json()
        if candidates:
            resp = client.get(f"/api/v1/candidates/detail/{candidates[0]['id']}")
            assert resp.status_code == 200
            data = resp.json()
            assert data["security_code"] == "600001"

    def test_candidate_not_found(self, client: TestClient) -> None:
        resp = client.get("/api/v1/candidates/detail/99999")
        assert resp.status_code == 404

    def test_task_status(self, client: TestClient, full_seed: None) -> None:
        resp = client.post("/api/v1/strategy-runs", json={
            "strategy_type": "first_board",
            "trade_date": str(_TRADE_DATE),
        })
        run_id = resp.json()["id"]
        task_resp = client.get(f"/api/v1/tasks/{run_id}")
        assert task_resp.status_code == 200
        assert task_resp.json()["status"] == "success"

    def test_strategy_run_all_types(self, client: TestClient, full_seed: None) -> None:
        for stype in ["first_board", "two_into_three", "dragon_leader"]:
            resp = client.post("/api/v1/strategy-runs", json={
                "strategy_type": stype,
                "trade_date": str(_TRADE_DATE),
            })
            assert resp.status_code == 200
