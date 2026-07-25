from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    Bar,
    Candidate,
    Exchange,
    LimitEvent,
    LimitEventType,
    MarketEmotion,
    MarketSnapshot,
    SectorSnapshot,
    SectorTier,
    Security,
    StrategyRun,
    StrategyType,
    TaskStatus,
)


def seed_training_bars(db_session: Session) -> None:
    observed_at = datetime(2026, 7, 21, 9, 30, tzinfo=UTC)
    security = Security(
        code="600001",
        name="训练银行",
        exchange=Exchange.SHANGHAI,
        board="main",
        source="test",
        observed_at=observed_at,
        created_at=observed_at,
    )
    db_session.add(security)
    db_session.flush()
    closes = [Decimal("10.00"), Decimal("10.50"), Decimal("11.00")]
    for index, close in enumerate(closes):
        db_session.add(
            Bar(
                security_id=security.id,
                period="1d",
                observed_at=observed_at + timedelta(minutes=index),
                open=close - Decimal("0.20"),
                high=close + Decimal("0.30"),
                low=close - Decimal("0.40"),
                close=close,
                volume=Decimal("100000"),
                amount=Decimal("1000000"),
                source="test",
            )
        )
    db_session.commit()


def test_training_session_order_finish_flow(client: TestClient, db_session: Session) -> None:
    seed_training_bars(db_session)

    response = client.post(
        "/api/v1/training/sessions",
        json={
            "security_code": "600001",
            "trade_date": "2026-07-21",
            "initial_cash": "100000",
            "mode": "replay",
        },
    )
    assert response.status_code == 200
    session_id = response.json()["id"]

    replay = client.get(f"/api/v1/training/sessions/{session_id}/replay").json()
    assert replay["current_bar"]["close"] == "10.0000"
    assert replay["visible_count"] == 1

    order = client.post(
        f"/api/v1/training/sessions/{session_id}/orders",
        json={"side": "buy", "quantity": 1000, "reason": "首根放量"},
    )
    assert order.status_code == 200
    assert order.json()["status"] == "filled"

    stepped = client.post(f"/api/v1/training/sessions/{session_id}/step", json={"step": 2})
    assert stepped.status_code == 200
    assert stepped.json()["current_bar"]["close"] == "11.0000"

    sell = client.post(
        f"/api/v1/training/sessions/{session_id}/orders",
        json={"side": "sell", "quantity": 1000, "reason": "达到训练目标"},
    )
    assert sell.status_code == 200

    journal = client.post(
        f"/api/v1/training/sessions/{session_id}/journal",
        json={"entry_type": "review", "content": "按计划执行", "tags": ["突破"]},
    )
    assert journal.status_code == 200

    finished = client.post(
        f"/api/v1/training/sessions/{session_id}/finish",
        json={"review_notes": "执行完整", "tags": ["突破"], "discipline_score": 90},
    )
    assert finished.status_code == 200
    assert finished.json()["status"] == "finished"

    detail = client.get(f"/api/v1/training/sessions/{session_id}").json()
    assert len(detail["orders"]) == 2
    assert len(detail["fills"]) == 2
    assert len(detail["journal_entries"]) == 1

    stats = client.get("/api/v1/training/stats").json()
    assert stats[0]["session_id"] == session_id
    assert stats[0]["trade_count"] == 2
    assert stats[0]["win_rate"] == 1.0
    assert stats[0]["total_return"] > 0

    filtered = client.get("/api/v1/training/sessions?security_code=600001&status=finished")
    assert filtered.status_code == 200
    assert [item["id"] for item in filtered.json()] == [session_id]

    curve = client.get(f"/api/v1/training/sessions/{session_id}/equity-curve")
    assert curve.status_code == 200
    curve_payload = curve.json()
    assert len(curve_payload) == 3
    assert float(curve_payload[-1]["equity"]) > 100000

    trade_metrics = client.get(f"/api/v1/training/sessions/{session_id}/trade-metrics")
    assert trade_metrics.status_code == 200
    metric = trade_metrics.json()[0]
    assert metric["holding_bars"] == 2
    assert metric["return_rate"] > 0
    assert metric["r_multiple"] > 0

    filtered_stats = client.get("/api/v1/training/stats?min_return=0")
    assert filtered_stats.status_code == 200
    assert filtered_stats.json()[0]["session_id"] == session_id

    ai_review = client.get(f"/api/v1/training/sessions/{session_id}/ai-review")
    assert ai_review.status_code == 200
    ai_payload = ai_review.json()
    assert ai_payload["session_id"] == session_id
    assert "收益率" in ai_payload["summary"]
    assert ai_payload["next_plan"]


def test_training_rejects_missing_bars(client: TestClient, db_session: Session) -> None:
    observed_at = datetime(2026, 7, 21, 9, 30, tzinfo=UTC)
    db_session.add(
        Security(
            code="600002",
            name="无行情",
            exchange=Exchange.SHANGHAI,
            board="main",
            source="test",
            observed_at=observed_at,
            created_at=observed_at,
        )
    )
    db_session.commit()

    response = client.post(
        "/api/v1/training/sessions",
        json={
            "security_code": "600002",
            "trade_date": str(date(2026, 7, 21)),
            "initial_cash": "100000",
        },
    )
    assert response.status_code == 400
    assert "没有可回放行情" in response.json()["detail"]


def test_daily_training_replay_starts_at_trade_date_then_reveals_future_days(
    client: TestClient,
    db_session: Session,
) -> None:
    observed_at = datetime(2026, 7, 21, 9, 30, tzinfo=UTC)
    security = Security(
        code="600003",
        name="历史样本",
        exchange=Exchange.SHANGHAI,
        board="main",
        source="test",
        observed_at=observed_at,
        created_at=observed_at,
    )
    db_session.add(security)
    db_session.flush()
    for index in range(5):
        close = Decimal("10.00") + Decimal(index)
        db_session.add(
            Bar(
                security_id=security.id,
                period="daily",
                observed_at=datetime(2026, 7, 20 + index, tzinfo=UTC),
                open=close,
                high=close,
                low=close,
                close=close,
                volume=Decimal("100000"),
                amount=Decimal("1000000"),
                source="test",
            )
        )
    db_session.commit()

    created = client.post(
        "/api/v1/training/sessions",
        json={
            "security_code": "600003",
            "trade_date": "2026-07-22",
            "initial_cash": "100000",
        },
    ).json()

    initial = client.get(f"/api/v1/training/sessions/{created['id']}/replay").json()
    assert initial["visible_count"] == 3
    assert initial["progress"] == 0.6
    assert initial["current_bar"]["observed_at"].startswith("2026-07-22")
    assert initial["current_bar"]["close"] == "12.0000"

    stepped = client.post(
        f"/api/v1/training/sessions/{created['id']}/step",
        json={"step": 1, "period": "daily"},
    ).json()
    assert stepped["visible_count"] == 4
    assert stepped["current_bar"]["observed_at"].startswith("2026-07-23")
    assert stepped["current_bar"]["close"] == "13.0000"


def test_create_training_sessions_from_candidates(client: TestClient, db_session: Session) -> None:
    seed_training_bars(db_session)
    now = datetime(2026, 7, 21, 16, 0, tzinfo=UTC)
    run = StrategyRun(
        strategy_type=StrategyType.FIRST_BOARD,
        trade_date=date(2026, 7, 21),
        status=TaskStatus.SUCCESS,
        rule_version="test",
        started_at=now,
        finished_at=now,
    )
    db_session.add(run)
    db_session.flush()
    db_session.add(
        Candidate(
            strategy_run_id=run.id,
            security_code="600001",
            security_name="训练银行",
            trade_date=date(2026, 7, 21),
            strategy_type=StrategyType.FIRST_BOARD,
            rank=1,
            inclusion_reason="测试候选",
            rule_version="test",
            created_at=now,
        )
    )
    db_session.commit()

    response = client.post(
        "/api/v1/training/sessions/from-candidates",
        json={
            "trade_date": "2026-07-21",
            "strategy_type": "first_board",
            "initial_cash": "100000",
            "mode": "blind",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["created"][0]["security_code"] == "600001"
    assert payload["created"][0]["source_candidate_id"] is not None
    assert payload["created"][0]["mode"] == "blind"
    assert payload["skipped"] == []

    session_id = payload["created"][0]["id"]
    writeback = client.post(f"/api/v1/training/sessions/{session_id}/writeback-candidate")
    assert writeback.status_code == 200
    assert writeback.json()["t_label"] == "TRAIN"


def test_training_market_attribution(client: TestClient, db_session: Session) -> None:
    seed_training_bars(db_session)
    now = datetime(2026, 7, 21, 16, 0, tzinfo=UTC)
    db_session.add(
        MarketSnapshot(
            trade_date=date(2026, 7, 21),
            limit_up_count=42,
            limit_down_count=5,
            broken_board_count=9,
            max_streak=4,
            emotion=MarketEmotion.ADVANCE,
            source="test",
            observed_at=now,
        )
    )
    db_session.add(
        LimitEvent(
            security_code="600001",
            security_name="训练银行",
            trade_date=date(2026, 7, 21),
            event_type=LimitEventType.FIRST_BOARD,
            board_count=1,
            sector_code="bank",
            source="test",
            observed_at=now,
        )
    )
    db_session.add(
        SectorSnapshot(
            sector_code="bank",
            trade_date=date(2026, 7, 21),
            tier=SectorTier.MAJOR,
            strength_score=88.0,
            source="test",
            observed_at=now,
        )
    )
    db_session.commit()
    created = client.post(
        "/api/v1/training/sessions",
        json={
            "security_code": "600001",
            "trade_date": "2026-07-21",
            "initial_cash": "100000",
        },
    ).json()

    response = client.get(
        f"/api/v1/training/sessions/{created['id']}/market-attribution"
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["market_emotion"] == "advance"
    assert payload["sector_code"] == "bank"
    assert payload["sector_strength_score"] == 88.0
