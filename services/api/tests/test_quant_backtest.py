from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from trade_workbench.domain.models import Bar, Exchange, SectorSnapshot, SectorTier, Security


def seed_quant_data(db_session: Session) -> None:
    base = datetime(2026, 1, 1, 15, 0, tzinfo=UTC)
    first = Security(
        code="600101",
        name="量化强势",
        exchange=Exchange.SHANGHAI,
        board="main",
        sector="机器人",
        source="test",
        observed_at=base,
        created_at=base,
    )
    second = Security(
        code="000202",
        name="量化稳健",
        exchange=Exchange.SHENZHEN,
        board="main",
        sector="消费",
        source="test",
        observed_at=base,
        created_at=base,
    )
    db_session.add_all([first, second])
    db_session.flush()
    for index in range(45):
        current = base + timedelta(days=index)
        first_close = Decimal("10") + Decimal(index) * Decimal("0.08")
        second_close = Decimal("12") + Decimal(index % 5) * Decimal("0.03")
        for security, close, volume in [
            (first, first_close, Decimal("9000000") + Decimal(index) * Decimal("10000")),
            (second, second_close, Decimal("6000000")),
        ]:
            db_session.add(
                Bar(
                    security_id=security.id,
                    period="daily",
                    observed_at=current,
                    open=close - Decimal("0.03"),
                    high=close + Decimal("0.10"),
                    low=close - Decimal("0.10"),
                    close=close,
                    volume=volume,
                    amount=close * volume,
                    source="test",
                )
            )
        trade_date = date(2026, 1, 1) + timedelta(days=index)
        db_session.add(
            SectorSnapshot(
                sector_code="机器人",
                trade_date=trade_date,
                limit_up_count=3,
                max_board=2,
                tier=SectorTier.MAJOR,
                echelon_gap=False,
                diffusion_speed=0.8,
                strength_score=85,
                source="test",
                observed_at=current,
            )
        )
    db_session.commit()


def test_quant_backtest_flow(client: TestClient, db_session: Session) -> None:
    seed_quant_data(db_session)

    factors = client.get("/api/v1/quant/factors")
    assert factors.status_code == 200
    factor_codes = {item["code"] for item in factors.json()}
    assert factor_codes >= {
        "momentum_5d",
        "sector_strength",
        "reversal_1d",
        "low_volatility_20d",
        "atr_14",
        "ma20_slope",
        "price_volume_corr_10d",
        "liquidity_shock",
        "intraday_strength",
    }

    strategy = client.post(
        "/api/v1/quant/strategies",
        json={
            "name": "测试多因子",
            "description": "测试",
            "universe": "all_a",
            "config": {
                "factors": {
                    "momentum_5d": 0.4,
                    "momentum_20d": 0.2,
                    "ma5_bias": 0.2,
                    "volume_ratio_5": 0.1,
                    "amount_rank": 0.05,
                    "sector_strength": 0.05,
                    "low_volatility_20d": 0.08,
                    "atr_14": 0.06,
                    "ma20_slope": 0.08,
                    "price_volume_corr_10d": 0.04,
                    "liquidity_shock": 0.04,
                    "intraday_strength": 0.02,
                },
                "top_n": 1,
                "max_positions": 1,
                "max_position_pct": 0.5,
                "min_amount": 1000,
                "min_price": 1,
                "max_price": 100,
                "holding_days": 5,
                "rebalance_interval": 1,
                "stop_loss_pct": 0.08,
                "take_profit_pct": 0.2,
                "fee_rate": 0.0003,
                "tax_rate": 0.0005,
                "slippage_rate": 0.0005,
                "exclude_st": True,
            },
            "enabled": True,
        },
    )
    assert strategy.status_code == 200
    strategy_id = strategy.json()["id"]

    update_response = client.put(
        f"/api/v1/quant/strategies/{strategy_id}",
        json={
            "name": "测试多因子更新",
            "description": "测试更新",
            "universe": "all_a",
            "config": {
                "factors": {
                    "momentum_5d": 0.4,
                    "sector_strength": 0.2,
                    "amount_rank": 0.2,
                    "low_volatility_20d": 0.2,
                },
                "top_n": 1,
                "max_positions": 1,
                "max_position_pct": 0.5,
                "min_amount": 1000,
                "min_price": 1,
                "max_price": 100,
                "holding_days": 5,
                "rebalance_interval": 1,
                "stop_loss_pct": 0.08,
                "take_profit_pct": 0.2,
                "fee_rate": 0.0003,
                "tax_rate": 0.0005,
                "slippage_rate": 0.0005,
                "exclude_st": True,
            },
            "enabled": True,
        },
    )
    assert update_response.status_code == 200
    assert update_response.json()["name"] == "测试多因子更新"

    response = client.post(
        "/api/v1/quant/backtests",
        json={
            "strategy_id": strategy_id,
            "name": "测试回测",
            "start_date": "2026-01-01",
            "end_date": "2026-02-14",
            "initial_cash": "1000000",
            "config": {},
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["run"]["status"] == "success"
    assert payload["run"]["trade_count"] > 0
    assert len(payload["equity"]) >= 30
    assert payload["trades"]
    buy_reason = next(
        trade["reason"] for trade in payload["trades"] if trade["side"] == "buy"
    )
    assert "low_volatility_20d" in buy_reason
    assert "ma20_slope" in buy_reason
    assert "price_volume_corr_10d" in buy_reason
    assert payload["analytics"]["benchmark"]
    assert payload["analytics"]["monthly_returns"]
    assert payload["analytics"]["factor_contributions"]

    history = client.get("/api/v1/quant/backtests")
    assert history.status_code == 200
    assert history.json()[0]["id"] == payload["run"]["id"]

    detail = client.get(f"/api/v1/quant/backtests/{payload['run']['id']}")
    assert detail.status_code == 200
    assert detail.json()["run"]["name"] == "测试回测"

    delete_response = client.delete(f"/api/v1/quant/strategies/{strategy_id}")
    assert delete_response.status_code == 200
    assert delete_response.json()["deleted"] is True
    detail_after_delete = client.get(f"/api/v1/quant/backtests/{payload['run']['id']}")
    assert detail_after_delete.status_code == 200
    assert detail_after_delete.json()["run"]["strategy_id"] is None


def test_quant_strategy_assistant_compile_save_and_run(
    client: TestClient,
    db_session: Session,
) -> None:
    seed_quant_data(db_session)

    capabilities = client.get("/api/v1/quant/strategy-assistant/capabilities")
    assert capabilities.status_code == 200
    assert capabilities.json()["examples"]
    assert "momentum_5d" in capabilities.json()["supported_factors"]

    compiled = client.post(
        "/api/v1/quant/strategy-assistant/compile",
        json={
            "prompt": (
                "选最近5日强势、板块也强、成交额大于1000万的股票，"
                "最多1只，单票50%，持有5天，止损8%，止盈20%，排除ST。"
            ),
            "base_config": {
                "factors": {},
                "top_n": 5,
                "max_positions": 5,
                "max_position_pct": 0.2,
                "min_amount": 1000,
                "min_price": 1,
                "max_price": 100,
                "holding_days": 5,
                "rebalance_interval": 1,
                "stop_loss_pct": 0.08,
                "take_profit_pct": 0.2,
                "fee_rate": 0.0003,
                "tax_rate": 0.0005,
                "slippage_rate": 0.0005,
                "exclude_st": True,
            },
            "strategy_name": "自然语言强势策略",
        },
    )
    assert compiled.status_code == 200
    compiled_payload = compiled.json()
    assert compiled_payload["config"]["top_n"] == 1
    assert compiled_payload["config"]["max_position_pct"] == 0.5
    assert Decimal(compiled_payload["config"]["min_amount"]) == Decimal("10000000.0")
    assert "momentum_5d" in compiled_payload["config"]["factors"]
    assert "sector_strength" in compiled_payload["config"]["factors"]
    assert "def handle_data" in compiled_payload["python_code"]

    strategy = client.post(
        "/api/v1/quant/strategies",
        json={
            "name": compiled_payload["name"],
            "description": compiled_payload["description"],
            "universe": "all_a",
            "config": compiled_payload["config"],
            "enabled": True,
        },
    )
    assert strategy.status_code == 200

    backtest = client.post(
        "/api/v1/quant/backtests",
        json={
            "strategy_id": strategy.json()["id"],
            "name": "自然语言策略回测",
            "start_date": "2026-01-01",
            "end_date": "2026-02-14",
            "initial_cash": "1000000",
            "config": {},
        },
    )
    assert backtest.status_code == 200
    assert backtest.json()["run"]["status"] == "success"
    assert backtest.json()["run"]["trade_count"] > 0
