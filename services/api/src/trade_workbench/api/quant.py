from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from trade_workbench.db.session import get_session
from trade_workbench.domain.models import (
    Bar,
    FactorDefinition,
    PaperOrderSide,
    QuantBacktestEquityPoint,
    QuantBacktestRun,
    QuantBacktestTrade,
    Security,
)
from trade_workbench.domain.schemas import (
    FactorDefinitionRead,
    QuantBacktestAnalytics,
    QuantBacktestBenchmarkPoint,
    QuantBacktestDataQuality,
    QuantBacktestDetail,
    QuantBacktestEquityPointRead,
    QuantBacktestExposure,
    QuantBacktestFactorContribution,
    QuantBacktestMonthlyReturn,
    QuantBacktestRiskStats,
    QuantBacktestRunRead,
    QuantBacktestRunRequest,
    QuantBacktestTradeRead,
    QuantBacktestTradeStats,
    QuantStrategyAssistantCapabilities,
    QuantStrategyAssistantRequest,
    QuantStrategyAssistantResponse,
    QuantStrategyCreate,
    QuantStrategyRead,
    QuantStrategyUpdate,
)
from trade_workbench.services.quant_backtest import QuantBacktestError, QuantBacktestService
from trade_workbench.services.quant_strategy_assistant import (
    assistant_capabilities,
    compile_strategy,
)

router = APIRouter(prefix="/api/v1/quant", tags=["quant"])
SessionDependency = Annotated[Session, Depends(get_session)]


def _service(session: Session) -> QuantBacktestService:
    return QuantBacktestService(session)


@router.get("/factors", response_model=list[FactorDefinitionRead])
def list_factors(session: SessionDependency) -> list[FactorDefinitionRead]:
    factors = _service(session).ensure_builtin_factors()
    return [FactorDefinitionRead.model_validate(item) for item in factors]


@router.post("/strategies", response_model=QuantStrategyRead)
def create_quant_strategy(
    body: QuantStrategyCreate,
    session: SessionDependency,
) -> QuantStrategyRead:
    strategy = _service(session).create_strategy(
        name=body.name,
        description=body.description,
        universe=body.universe,
        config=body.config,
        enabled=body.enabled,
    )
    return QuantStrategyRead.model_validate(strategy)


@router.get("/strategies", response_model=list[QuantStrategyRead])
def list_quant_strategies(session: SessionDependency) -> list[QuantStrategyRead]:
    return [QuantStrategyRead.model_validate(item) for item in _service(session).list_strategies()]


@router.put("/strategies/{strategy_id}", response_model=QuantStrategyRead)
def update_quant_strategy(
    strategy_id: int,
    body: QuantStrategyUpdate,
    session: SessionDependency,
) -> QuantStrategyRead:
    strategy = _service(session).update_strategy(
        strategy_id=strategy_id,
        name=body.name,
        description=body.description,
        universe=body.universe,
        config=body.config,
        enabled=body.enabled,
    )
    if strategy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="量化策略不存在")
    return QuantStrategyRead.model_validate(strategy)


@router.delete("/strategies/{strategy_id}")
def delete_quant_strategy(strategy_id: int, session: SessionDependency) -> dict[str, bool]:
    deleted = _service(session).delete_strategy(strategy_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="量化策略不存在")
    return {"deleted": True}


@router.get("/strategy-assistant/capabilities", response_model=QuantStrategyAssistantCapabilities)
def get_strategy_assistant_capabilities() -> QuantStrategyAssistantCapabilities:
    return assistant_capabilities()


@router.post("/strategy-assistant/compile", response_model=QuantStrategyAssistantResponse)
def compile_quant_strategy(
    body: QuantStrategyAssistantRequest,
    session: SessionDependency,
) -> QuantStrategyAssistantResponse:
    return compile_strategy(body, session)


@router.post("/backtests", response_model=QuantBacktestDetail)
def run_quant_backtest(
    body: QuantBacktestRunRequest,
    session: SessionDependency,
) -> QuantBacktestDetail:
    try:
        run = _service(session).run_backtest(body)
    except QuantBacktestError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    return _backtest_detail(session, run)


@router.get("/backtests", response_model=list[QuantBacktestRunRead])
def list_quant_backtests(
    session: SessionDependency,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[QuantBacktestRunRead]:
    return [
        QuantBacktestRunRead.model_validate(item)
        for item in _service(session).list_runs(limit)
    ]


@router.get("/backtests/{run_id}", response_model=QuantBacktestDetail)
def get_quant_backtest(run_id: int, session: SessionDependency) -> QuantBacktestDetail:
    run = _service(session).get_run(run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="回测不存在")
    return _backtest_detail(session, run)


def _backtest_detail(session: Session, run: QuantBacktestRun) -> QuantBacktestDetail:
    equity = list(
        session.scalars(
            select(QuantBacktestEquityPoint)
            .where(QuantBacktestEquityPoint.run_id == run.id)
            .order_by(QuantBacktestEquityPoint.trade_date.asc())
        )
    )
    trades = list(
        session.scalars(
            select(QuantBacktestTrade)
            .where(QuantBacktestTrade.run_id == run.id)
            .order_by(QuantBacktestTrade.trade_date.desc(), QuantBacktestTrade.id.desc())
        )
    )
    analytics = _analytics(session, run, equity, trades)
    diagnostics: list[str] = []
    if len(equity) < 30:
        diagnostics.append("回测交易日不足30个，统计稳定性较弱。")
    if run.trade_count == 0:
        diagnostics.append("本次策略没有产生交易，请放宽成交额、价格或因子筛选条件。")
    if run.max_drawdown > 0.2:
        diagnostics.append("最大回撤超过20%，需要检查止损、仓位和选股因子稳定性。")
    if not analytics.data_quality.benchmark_available:
        diagnostics.append("当前区间缺少足够横截面日线，基准对比只能展示策略自身净值。")
    return QuantBacktestDetail(
        run=QuantBacktestRunRead.model_validate(run),
        equity=[QuantBacktestEquityPointRead.model_validate(item) for item in equity],
        trades=[QuantBacktestTradeRead.model_validate(item) for item in trades],
        analytics=analytics,
        diagnostics=diagnostics,
    )


def _analytics(
    session: Session,
    run: QuantBacktestRun,
    equity: list[QuantBacktestEquityPoint],
    trades: list[QuantBacktestTrade],
) -> QuantBacktestAnalytics:
    ordered_trades = sorted(trades, key=lambda item: (item.trade_date, item.id))
    daily_returns = _daily_returns(equity)
    benchmark = _benchmark(session, run, equity, daily_returns)
    return QuantBacktestAnalytics(
        benchmark=benchmark,
        monthly_returns=_monthly_returns(equity, ordered_trades),
        trade_stats=_trade_stats(ordered_trades),
        risk_stats=_risk_stats(run, equity, daily_returns),
        exposure=_exposure(equity),
        factor_contributions=_factor_contributions(session, ordered_trades, run),
        data_quality=_data_quality(session, equity, ordered_trades, benchmark),
    )


def _daily_returns(equity: list[QuantBacktestEquityPoint]) -> list[tuple[int, float]]:
    result: list[tuple[int, float]] = []
    for index in range(1, len(equity)):
        previous = float(equity[index - 1].equity)
        current = float(equity[index].equity)
        result.append((index, current / previous - 1 if previous else 0.0))
    return result


def _benchmark(
    session: Session,
    run: QuantBacktestRun,
    equity: list[QuantBacktestEquityPoint],
    daily_returns: list[tuple[int, float]],
) -> list[QuantBacktestBenchmarkPoint]:
    if not equity:
        return []
    rows = session.execute(
        select(Security.code, Bar)
        .join(Bar, Bar.security_id == Security.id)
        .where(Bar.period == "daily")
        .where(Bar.observed_at >= run.start_date)
        .where(Bar.observed_at < run.end_date + timedelta(days=1))
    ).all()
    prices_by_date: dict[object, dict[str, float]] = defaultdict(dict)
    for code, bar in rows:
        prices_by_date[bar.observed_at.date()][code] = float(bar.close)
    strategy_value = 1.0
    benchmark_value = 1.0
    result = [
        QuantBacktestBenchmarkPoint(
            trade_date=equity[0].trade_date,
            strategy_return=0.0,
            benchmark_return=0.0,
            excess_return=0.0,
        )
    ]
    for index, strategy_return in daily_returns:
        current_date = equity[index].trade_date
        previous_date = equity[index - 1].trade_date
        previous_prices = prices_by_date.get(previous_date, {})
        current_prices = prices_by_date.get(current_date, {})
        returns = [
            current_prices[code] / previous_prices[code] - 1
            for code in current_prices.keys() & previous_prices.keys()
            if previous_prices[code] > 0
        ]
        benchmark_day_return = sum(returns) / len(returns) if returns else 0.0
        strategy_value *= 1 + strategy_return
        benchmark_value *= 1 + benchmark_day_return
        result.append(
            QuantBacktestBenchmarkPoint(
                trade_date=current_date,
                strategy_return=strategy_value - 1,
                benchmark_return=benchmark_value - 1,
                excess_return=strategy_value - benchmark_value,
            )
        )
    return result


def _monthly_returns(
    equity: list[QuantBacktestEquityPoint],
    trades: list[QuantBacktestTrade],
) -> list[QuantBacktestMonthlyReturn]:
    by_month: dict[str, list[QuantBacktestEquityPoint]] = defaultdict(list)
    sells_by_month: dict[str, list[QuantBacktestTrade]] = defaultdict(list)
    for item in equity:
        by_month[item.trade_date.strftime("%Y-%m")].append(item)
    for trade in trades:
        if trade.side == PaperOrderSide.SELL:
            sells_by_month[trade.trade_date.strftime("%Y-%m")].append(trade)
    result: list[QuantBacktestMonthlyReturn] = []
    for month, points in sorted(by_month.items()):
        first = float(points[0].equity)
        last = float(points[-1].equity)
        sells = sells_by_month.get(month, [])
        wins = sum(1 for item in sells if item.pnl > 0)
        result.append(
            QuantBacktestMonthlyReturn(
                month=month,
                return_rate=last / first - 1 if first else 0.0,
                trade_count=len(sells),
                win_rate=wins / len(sells) if sells else 0.0,
            )
        )
    return result


def _trade_stats(trades: list[QuantBacktestTrade]) -> QuantBacktestTradeStats:
    sells = [item for item in trades if item.side == PaperOrderSide.SELL]
    pnls = [float(item.pnl) for item in sells]
    wins = [item for item in pnls if item > 0]
    losses = [item for item in pnls if item < 0]
    gross_win = sum(wins)
    gross_loss = abs(sum(losses))
    consecutive_losses = 0
    max_consecutive_losses = 0
    for pnl in pnls:
        consecutive_losses = consecutive_losses + 1 if pnl < 0 else 0
        max_consecutive_losses = max(max_consecutive_losses, consecutive_losses)
    return QuantBacktestTradeStats(
        buy_count=sum(1 for item in trades if item.side == PaperOrderSide.BUY),
        sell_count=len(sells),
        avg_pnl=sum(pnls) / len(pnls) if pnls else 0,
        avg_win=sum(wins) / len(wins) if wins else 0,
        avg_loss=sum(losses) / len(losses) if losses else 0,
        best_trade=max(pnls) if pnls else 0,
        worst_trade=min(pnls) if pnls else 0,
        profit_factor=gross_win / gross_loss if gross_loss else (gross_win if gross_win else 0.0),
        avg_holding_days=sum(item.holding_days for item in sells) / len(sells) if sells else 0.0,
        max_consecutive_losses=max_consecutive_losses,
    )


def _risk_stats(
    run: QuantBacktestRun,
    equity: list[QuantBacktestEquityPoint],
    daily_returns: list[tuple[int, float]],
) -> QuantBacktestRiskStats:
    returns = [item[1] for item in daily_returns]
    downside = [min(0.0, item) for item in returns]
    volatility = _stddev(returns) * math.sqrt(252)
    downside_volatility = _stddev(downside) * math.sqrt(252)
    positive_days = sum(1 for item in returns if item > 0)
    negative_days = sum(1 for item in returns if item < 0)
    positions = [item.position_count for item in equity]
    return QuantBacktestRiskStats(
        volatility=volatility,
        downside_volatility=downside_volatility,
        sortino=run.annual_return / downside_volatility if downside_volatility else 0.0,
        calmar=run.annual_return / run.max_drawdown if run.max_drawdown else 0.0,
        best_day=max(returns) if returns else 0.0,
        worst_day=min(returns) if returns else 0.0,
        positive_days=positive_days,
        negative_days=negative_days,
        avg_position_count=sum(positions) / len(positions) if positions else 0.0,
        max_position_count=max(positions) if positions else 0,
    )


def _exposure(equity: list[QuantBacktestEquityPoint]) -> list[QuantBacktestExposure]:
    return [
        QuantBacktestExposure(
            date=item.trade_date,
            cash_ratio=float(item.cash / item.equity) if item.equity else 0.0,
            position_count=item.position_count,
        )
        for item in equity
    ]


def _factor_contributions(
    session: Session,
    trades: list[QuantBacktestTrade],
    run: QuantBacktestRun,
) -> list[QuantBacktestFactorContribution]:
    config = json.loads(run.config_json)
    weights = config.get("factors", {})
    factor_names = {
        item.code: item.name
        for item in session.scalars(select(FactorDefinition).where(FactorDefinition.enabled))
    }
    values: dict[str, list[float]] = defaultdict(list)
    for trade in trades:
        if trade.side != PaperOrderSide.BUY or "factors=" not in trade.reason:
            continue
        try:
            factors = json.loads(trade.reason.split("factors=", 1)[1])
        except json.JSONDecodeError:
            continue
        for code, value in factors.items():
            values[code].append(float(value))
    result = []
    for code, weight in weights.items():
        avg_value = sum(values.get(code, [])) / len(values[code]) if values.get(code) else 0.0
        result.append(
            QuantBacktestFactorContribution(
                code=code,
                name=factor_names.get(code, code),
                weight=float(weight),
                avg_value=avg_value,
                contribution=avg_value * float(weight),
            )
        )
    return sorted(result, key=lambda item: abs(item.contribution), reverse=True)


def _data_quality(
    session: Session,
    equity: list[QuantBacktestEquityPoint],
    trades: list[QuantBacktestTrade],
    benchmark: list[QuantBacktestBenchmarkPoint],
) -> QuantBacktestDataQuality:
    start = equity[0].trade_date if equity else None
    end = equity[-1].trade_date if equity else None
    securities_seen = len({item.security_code for item in trades})
    missing_price_trades = sum(1 for item in trades if item.price <= 0)
    available_benchmark_days = sum(1 for item in benchmark if item.benchmark_return != 0)
    if start and end:
        universe_count = session.scalar(
            select(func.count(func.distinct(Bar.security_id)))
            .where(Bar.period == "daily")
            .where(Bar.observed_at >= start)
            .where(Bar.observed_at < end + timedelta(days=1))
        )
        securities_seen = max(securities_seen, int(universe_count or 0))
    return QuantBacktestDataQuality(
        trade_days=len(equity),
        securities_seen=securities_seen,
        missing_price_trades=missing_price_trades,
        start_date=start,
        end_date=end,
        benchmark_available=available_benchmark_days >= max(5, len(benchmark) // 3),
    )


def _stddev(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    avg = sum(values) / len(values)
    variance = sum((item - avg) ** 2 for item in values) / (len(values) - 1)
    return math.sqrt(variance)
