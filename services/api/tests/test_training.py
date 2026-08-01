import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    AIModelConfig,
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


def seed_comprehensive_training_data(db_session: Session) -> None:
    base = datetime(2026, 7, 21, 15, 0, tzinfo=UTC)
    first = Security(
        code="600011",
        name="综合龙头",
        exchange=Exchange.SHANGHAI,
        board="main",
        sector="机器人",
        source="test",
        observed_at=base,
        created_at=base,
    )
    second = Security(
        code="000022",
        name="综合跟风",
        exchange=Exchange.SHENZHEN,
        board="main",
        sector="机器人",
        source="test",
        observed_at=base,
        created_at=base,
    )
    db_session.add_all([first, second])
    db_session.flush()
    closes = {
        first.id: [Decimal("10.00"), Decimal("11.00"), Decimal("12.00")],
        second.id: [Decimal("8.00"), Decimal("8.40"), Decimal("8.20")],
    }
    for offset in range(3):
        current = base + timedelta(days=offset)
        for security_id, values in closes.items():
            close = values[offset]
            db_session.add(
                Bar(
                    security_id=security_id,
                    period="daily",
                    observed_at=current,
                    open=close - Decimal("0.20"),
                    high=close + Decimal("0.40"),
                    low=close - Decimal("0.30"),
                    close=close,
                    volume=Decimal("100000"),
                    amount=close * Decimal("100000"),
                    source="test",
                )
            )
    for offset in range(2):
        trade_date = date(2026, 7, 21) + timedelta(days=offset)
        db_session.add(
            MarketSnapshot(
                trade_date=trade_date,
                limit_up_count=2,
                limit_down_count=0,
                broken_board_count=1,
                max_streak=2,
                emotion=MarketEmotion.ADVANCE,
                source="test",
                observed_at=base + timedelta(days=offset),
            )
        )
        db_session.add(
            LimitEvent(
                security_code="600011",
                security_name="综合龙头",
                trade_date=trade_date,
                event_type=LimitEventType.SECOND_BOARD,
                board_count=2,
                sector_code="机器人",
                source="akshare_zt_pool",
                observed_at=base + timedelta(days=offset),
            )
        )
    db_session.commit()


def test_comprehensive_training_persistent_flow(
    client: TestClient,
    db_session: Session,
) -> None:
    seed_comprehensive_training_data(db_session)

    created = client.post(
        "/api/v1/training/comprehensive/sessions",
        json={
            "start_date": "2026-07-22",
            "initial_cash": "100000",
            "mode": "dragon",
            "name": "综合训练测试",
        },
    )
    assert created.status_code == 200
    detail = created.json()
    session_id = detail["session"]["id"]
    assert detail["can_see_trade_date"] == "2026-07-21"
    assert detail["context"]["limit_ladder"]

    bought = client.post(
        f"/api/v1/training/comprehensive/sessions/{session_id}/orders",
        json={
            "side": "buy",
            "security_code": "600011",
            "quantity": 1000,
            "reason": "机器人板块龙头",
            "plan": "次日不及预期卖出",
            "risk": "跌破五日线",
        },
    )
    assert bought.status_code == 200
    after_buy = bought.json()
    assert after_buy["positions"][0]["quantity"] == 1000
    assert after_buy["session"]["cash"] == "88996.7000"

    stepped = client.post(
        f"/api/v1/training/comprehensive/sessions/{session_id}/step",
        json={"step": 1},
    )
    assert stepped.status_code == 200
    assert stepped.json()["session"]["current_date"] == "2026-07-23"

    sold = client.post(
        f"/api/v1/training/comprehensive/sessions/{session_id}/orders",
        json={
            "side": "sell",
            "security_code": "600011",
            "quantity": 1000,
            "reason": "达到计划卖点",
            "plan": "",
            "risk": "",
        },
    )
    assert sold.status_code == 200
    after_sell = sold.json()
    assert after_sell["positions"] == []
    assert after_sell["win_rate"] == 1.0
    assert after_sell["trade_count"] == 2

    journal = client.post(
        f"/api/v1/training/comprehensive/sessions/{session_id}/journal",
        json={"entry_type": "review", "content": "执行符合计划", "tags": ["dragon"]},
    )
    assert journal.status_code == 200
    assert journal.json()["journal_entries"][0]["content"] == "执行符合计划"

    review = client.get(f"/api/v1/training/comprehensive/sessions/{session_id}/ai-review")
    assert review.status_code == 200
    assert review.json()["execution_score"] >= 0

    finished = client.post(
        f"/api/v1/training/comprehensive/sessions/{session_id}/finish",
        json={"review_notes": "完成一轮", "tags": ["dragon"], "discipline_score": 88},
    )
    assert finished.status_code == 200
    assert finished.json()["session"]["status"] == "finished"


def test_comprehensive_training_rejects_incomplete_orders_and_invalid_rewind(
    client: TestClient,
    db_session: Session,
) -> None:
    seed_comprehensive_training_data(db_session)

    created = client.post(
        "/api/v1/training/comprehensive/sessions",
        json={
            "start_date": "2026-07-22",
            "initial_cash": "100000",
            "mode": "dragon",
            "name": "综合训练风控测试",
        },
    ).json()
    session_id = created["session"]["id"]

    odd_lot = client.post(
        f"/api/v1/training/comprehensive/sessions/{session_id}/orders",
        json={
            "side": "buy",
            "security_code": "600011",
            "quantity": 99,
            "reason": "机器人板块龙头",
            "plan": "次日不及预期卖出",
            "risk": "跌破五日线",
        },
    )
    assert odd_lot.status_code == 400
    assert "100" in odd_lot.text

    missing_plan = client.post(
        f"/api/v1/training/comprehensive/sessions/{session_id}/orders",
        json={
            "side": "buy",
            "security_code": "600011",
            "quantity": 1000,
            "reason": "机器人板块龙头",
            "plan": "",
            "risk": "跌破五日线",
        },
    )
    assert missing_plan.status_code == 400
    assert "交易计划" in missing_plan.text

    bought = client.post(
        f"/api/v1/training/comprehensive/sessions/{session_id}/orders",
        json={
            "side": "buy",
            "security_code": "600011",
            "quantity": 1000,
            "reason": "机器人板块龙头",
            "plan": "次日不及预期卖出",
            "risk": "跌破五日线",
        },
    )
    assert bought.status_code == 200

    rewound = client.post(
        f"/api/v1/training/comprehensive/sessions/{session_id}/step",
        json={"step": -1},
    )
    assert rewound.status_code == 400
    assert "不能回退" in rewound.text


def test_comprehensive_training_rejects_start_date_without_data(
    client: TestClient,
    db_session: Session,
) -> None:
    seed_comprehensive_training_data(db_session)

    response = client.post(
        "/api/v1/training/comprehensive/sessions",
        json={
            "start_date": "2026-07-20",
            "initial_cash": "100000",
            "mode": "dragon",
            "name": "无数据训练",
        },
    )

    assert response.status_code == 400
    assert "日线数据" in response.text


def test_training_session_order_finish_flow(
    client: TestClient,
    db_session: Session,
    monkeypatch,
) -> None:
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

    captured_prompt: dict[str, str] = {}

    def fake_analyze(_self, prompt: str) -> str:
        captured_prompt["value"] = prompt
        return json.dumps(
            {
                "summary": "真实AI分析：买入情况、卖出情况、账户结果均已结合K线和成交数据。",
                "repeated_errors": ["买入后需要持续跟踪趋势强度"],
                "next_plan": ["下一轮继续按相同规则训练"],
                "execution_score": 91,
            },
            ensure_ascii=False,
        )

    monkeypatch.setattr(
        "trade_workbench.services.training.OpenAICompatibleClient.analyze",
        fake_analyze,
    )
    db_session.add(
        AIModelConfig(
            id=1,
            provider="openai-compatible",
            base_url="https://example.test/v1",
            model="test-model",
            api_key="sk-test",
            temperature=0.2,
            max_tokens=1000,
            timeout_seconds=10,
            enabled=True,
            created_at=datetime(2026, 7, 21, 16, 0, tzinfo=UTC),
            updated_at=datetime(2026, 7, 21, 16, 0, tzinfo=UTC),
        )
    )
    db_session.commit()

    ai_review = client.get(f"/api/v1/training/sessions/{session_id}/ai-review")
    assert ai_review.status_code == 200
    ai_payload = ai_review.json()
    assert ai_payload["session_id"] == session_id
    assert "真实AI分析" in ai_payload["summary"]
    assert "买入情况" in ai_payload["summary"]
    assert "卖出情况" in ai_payload["summary"]
    assert "账户结果" in ai_payload["summary"]
    assert ai_payload["next_plan"]
    prompt_payload = json.loads(captured_prompt["value"])
    assert prompt_payload["fills"]
    assert prompt_payload["orders"]
    assert prompt_payload["bars"]

    deleted = client.delete(f"/api/v1/training/sessions/{session_id}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True

    missing = client.get(f"/api/v1/training/sessions/{session_id}")
    assert missing.status_code == 404

    sessions_after_delete = client.get("/api/v1/training/sessions")
    assert sessions_after_delete.status_code == 200
    assert session_id not in [item["id"] for item in sessions_after_delete.json()]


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


def test_training_delete_all_sessions(client: TestClient, db_session: Session) -> None:
    seed_training_bars(db_session)
    for trade_date in ("2026-07-21", "2026-07-22"):
        response = client.post(
            "/api/v1/training/sessions",
            json={
                "security_code": "600001",
                "trade_date": trade_date,
                "initial_cash": "100000",
            },
        )
        assert response.status_code == 200

    deleted = client.delete("/api/v1/training/sessions")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] == 2

    sessions = client.get("/api/v1/training/sessions")
    assert sessions.status_code == 200
    assert sessions.json() == []


def test_training_low_price_full_position_pnl_matches_cash(
    client: TestClient,
    db_session: Session,
) -> None:
    observed_at = datetime(2026, 1, 8, 15, 0, tzinfo=UTC)
    security = Security(
        code="002005",
        name="Low Price Sample",
        exchange=Exchange.SHENZHEN,
        board="main",
        source="test",
        observed_at=observed_at,
        created_at=observed_at,
    )
    db_session.add(security)
    db_session.flush()
    for index, close in enumerate([Decimal("2.6300"), Decimal("2.8400")]):
        db_session.add(
            Bar(
                security_id=security.id,
                period="daily",
                observed_at=observed_at + timedelta(days=index),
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
            "security_code": "002005",
            "trade_date": "2026-01-08",
            "initial_cash": "100000",
        },
    ).json()
    session_id = created["id"]

    buy = client.post(
        f"/api/v1/training/sessions/{session_id}/orders",
        json={"side": "buy", "quantity": 38000, "reason": "full buy"},
    )
    assert buy.status_code == 200
    after_buy = client.get(f"/api/v1/training/sessions/{session_id}/replay").json()
    assert after_buy["equity"] == "99970.0180"

    stepped = client.post(f"/api/v1/training/sessions/{session_id}/step", json={"step": 1})
    assert stepped.status_code == 200
    sell = client.post(
        f"/api/v1/training/sessions/{session_id}/orders",
        json={"side": "sell", "quantity": 38000, "reason": "full sell"},
    )
    assert sell.status_code == 200

    detail = client.get(f"/api/v1/training/sessions/{session_id}").json()
    realized = Decimal(detail["realized_pnl"])
    cash_return = Decimal(detail["cash"]) - Decimal(detail["initial_cash"])
    assert realized == cash_return
    assert realized == Decimal("7917.6420")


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


def test_blind_training_can_auto_select_security_when_code_is_blank(
    client: TestClient,
    db_session: Session,
) -> None:
    observed_at = datetime(2026, 7, 21, 15, 0, tzinfo=UTC)
    security = Security(
        code="600004",
        name="Blind Sample",
        exchange=Exchange.SHANGHAI,
        board="main",
        source="test",
        observed_at=observed_at,
        created_at=observed_at,
    )
    db_session.add(security)
    db_session.flush()
    for index in range(3):
        close = Decimal("10.00") + Decimal(index)
        db_session.add(
            Bar(
                security_id=security.id,
                period="daily",
                observed_at=datetime(2026, 7, 21 + index, 15, 0, tzinfo=UTC),
                open=close,
                high=close + Decimal("0.50"),
                low=close - Decimal("0.50"),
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
            "security_code": "",
            "trade_date": "2026-07-22",
            "initial_cash": "100000",
            "mode": "blind",
        },
    )

    assert created.status_code == 200
    payload = created.json()
    assert payload["security_code"] == "600004"
    assert payload["mode"] == "blind"

    replay = client.get(f"/api/v1/training/sessions/{payload['id']}/replay")
    assert replay.status_code == 200
    assert replay.json()["current_bar"]["observed_at"].startswith("2026-07-22")

    latest_available = client.post(
        "/api/v1/training/sessions",
        json={
            "security_code": "",
            "trade_date": "2026-07-30",
            "initial_cash": "100000",
            "mode": "blind",
        },
    )
    assert latest_available.status_code == 200
    latest_replay = client.get(
        f"/api/v1/training/sessions/{latest_available.json()['id']}/replay"
    )
    assert latest_replay.status_code == 200
    assert latest_replay.json()["current_bar"]["observed_at"].startswith("2026-07-23")


def test_non_blind_training_rejects_blank_security_code(client: TestClient) -> None:
    response = client.post(
        "/api/v1/training/sessions",
        json={
            "security_code": "",
            "trade_date": "2026-07-22",
            "initial_cash": "100000",
            "mode": "replay",
        },
    )

    assert response.status_code == 400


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
