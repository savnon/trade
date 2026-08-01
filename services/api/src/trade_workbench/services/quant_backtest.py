from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    Bar,
    FactorDefinition,
    PaperOrderSide,
    QuantBacktestEquityPoint,
    QuantBacktestRun,
    QuantBacktestStatus,
    QuantBacktestTrade,
    QuantStrategy,
    SectorSnapshot,
    Security,
    SecurityStatus,
)
from trade_workbench.domain.schemas import QuantBacktestRunRequest, QuantStrategyConfig


class QuantBacktestError(ValueError):
    pass


BUILTIN_FACTORS: list[dict[str, str | int]] = [
    {
        "code": "momentum_5d",
        "name": "5日动量",
        "category": "alpha",
        "direction": 1,
        "description": "最近5个交易日收盘收益率，衡量短线惯性。",
    },
    {
        "code": "momentum_20d",
        "name": "20日动量",
        "category": "alpha",
        "direction": 1,
        "description": "最近20个交易日收盘收益率，衡量阶段趋势。",
    },
    {
        "code": "ma5_bias",
        "name": "MA5乖离",
        "category": "alpha",
        "direction": 1,
        "description": "收盘价相对5日均线的偏离度。",
    },
    {
        "code": "volume_ratio_5",
        "name": "5日量比",
        "category": "alpha",
        "direction": 1,
        "description": "当日成交量相对近5日均量，衡量放量强度。",
    },
    {
        "code": "amount_rank",
        "name": "成交额分位",
        "category": "liquidity",
        "direction": 1,
        "description": "当日成交额横截面分位，衡量流动性和资金关注度。",
    },
    {
        "code": "sector_strength",
        "name": "板块强度",
        "category": "beta",
        "direction": 1,
        "description": "所属板块当日强度分数，衡量板块Beta暴露。",
    },
    {
        "code": "reversal_1d",
        "name": "1日反转",
        "category": "alpha",
        "direction": 1,
        "description": "前一交易日跌幅越大得分越高，参考短期反转因子。",
    },
    {
        "code": "low_volatility_20d",
        "name": "20日低波动",
        "category": "risk",
        "direction": 1,
        "description": "20日收盘收益波动越低得分越高，用于控制风险暴露。",
    },
    {
        "code": "atr_14",
        "name": "14日ATR风险",
        "category": "risk",
        "direction": 1,
        "description": "14日平均真实波幅占收盘比率，波动越低得分越高。",
    },
    {
        "code": "ma20_slope",
        "name": "MA20斜率",
        "category": "alpha",
        "direction": 1,
        "description": "20日均线的近期斜率，衡量中短期趋势方向。",
    },
    {
        "code": "price_volume_corr_10d",
        "name": "10日价量相关",
        "category": "alpha",
        "direction": 1,
        "description": "10日收盘收益与成交量变化的相关性，衡量量价配合。",
    },
    {
        "code": "liquidity_shock",
        "name": "流动性冲击",
        "category": "liquidity",
        "direction": 1,
        "description": "当日成交额相对20日平均成交额的异常强度。",
    },
    {
        "code": "intraday_strength",
        "name": "日内强度",
        "category": "alpha",
        "direction": 1,
        "description": "收盘价在当日高低点区间的位置，衡量日内承接力。",
    },
]


@dataclass
class Position:
    code: str
    name: str
    quantity: int
    avg_cost: Decimal
    entry_date: date


class QuantBacktestService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def ensure_builtin_factors(self) -> list[FactorDefinition]:
        now = datetime.now(UTC)
        result: list[FactorDefinition] = []
        for item in BUILTIN_FACTORS:
            factor = self.session.scalar(
                select(FactorDefinition).where(FactorDefinition.code == item["code"])
            )
            if factor is None:
                factor = FactorDefinition(
                    code=str(item["code"]),
                    name=str(item["name"]),
                    category=str(item["category"]),
                    description=str(item["description"]),
                    direction=int(item["direction"]),
                    enabled=True,
                    version="1.0.0",
                    created_at=now,
                    updated_at=now,
                )
                self.session.add(factor)
            else:
                factor.name = str(item["name"])
                factor.category = str(item["category"])
                factor.description = str(item["description"])
                factor.direction = int(item["direction"])
                factor.updated_at = now
            result.append(factor)
        self.session.commit()
        return result

    def create_strategy(
        self,
        name: str,
        description: str,
        universe: str,
        config: QuantStrategyConfig,
        enabled: bool,
    ) -> QuantStrategy:
        now = datetime.now(UTC)
        strategy = QuantStrategy(
            name=name.strip() or "短线多因子策略",
            description=description.strip(),
            universe=universe,
            config_json=config.model_dump_json(),
            enabled=enabled,
            created_at=now,
            updated_at=now,
        )
        self.session.add(strategy)
        self.session.commit()
        self.session.refresh(strategy)
        return strategy

    def list_strategies(self) -> list[QuantStrategy]:
        return list(
            self.session.scalars(
                select(QuantStrategy).order_by(
                    QuantStrategy.updated_at.desc(),
                    QuantStrategy.id.desc(),
                )
            )
        )

    def update_strategy(
        self,
        strategy_id: int,
        name: str,
        description: str,
        universe: str,
        config: QuantStrategyConfig,
        enabled: bool,
    ) -> QuantStrategy | None:
        strategy = self.session.get(QuantStrategy, strategy_id)
        if strategy is None:
            return None
        strategy.name = name.strip() or strategy.name
        strategy.description = description.strip()
        strategy.universe = universe
        strategy.config_json = config.model_dump_json()
        strategy.enabled = enabled
        strategy.updated_at = datetime.now(UTC)
        self.session.commit()
        self.session.refresh(strategy)
        return strategy

    def delete_strategy(self, strategy_id: int) -> bool:
        strategy = self.session.get(QuantStrategy, strategy_id)
        if strategy is None:
            return False
        runs = self.session.scalars(
            select(QuantBacktestRun).where(QuantBacktestRun.strategy_id == strategy_id)
        )
        for run in runs:
            run.strategy_id = None
        self.session.delete(strategy)
        self.session.commit()
        return True

    def list_runs(self, limit: int = 50) -> list[QuantBacktestRun]:
        return list(
            self.session.scalars(
                select(QuantBacktestRun)
                .order_by(QuantBacktestRun.started_at.desc(), QuantBacktestRun.id.desc())
                .limit(limit)
            )
        )

    def get_run(self, run_id: int) -> QuantBacktestRun | None:
        return self.session.get(QuantBacktestRun, run_id)

    def run_backtest(self, request: QuantBacktestRunRequest) -> QuantBacktestRun:
        if request.end_date <= request.start_date:
            raise QuantBacktestError("回测结束日期必须晚于开始日期。")
        config = request.config
        if request.strategy_id is not None:
            strategy = self.session.get(QuantStrategy, request.strategy_id)
            if strategy is None:
                raise QuantBacktestError("量化策略不存在。")
            config = QuantStrategyConfig.model_validate(json.loads(strategy.config_json))

        dates = self._trade_dates(request.start_date, request.end_date)
        if len(dates) < 30:
            raise QuantBacktestError("回测区间日线数据不足，至少需要30个交易日。")

        now = datetime.now(UTC)
        run = QuantBacktestRun(
            strategy_id=request.strategy_id,
            name=request.name.strip() or "短线多因子回测",
            start_date=request.start_date,
            end_date=request.end_date,
            initial_cash=request.initial_cash,
            config_json=config.model_dump_json(),
            status=QuantBacktestStatus.RUNNING,
            total_return=0.0,
            annual_return=0.0,
            max_drawdown=0.0,
            sharpe=0.0,
            win_rate=0.0,
            turnover=0.0,
            trade_count=0,
            error_message="",
            started_at=now,
        )
        self.session.add(run)
        self.session.flush()

        try:
            self._simulate(run, dates, config)
            run.status = QuantBacktestStatus.SUCCESS
            run.finished_at = datetime.now(UTC)
            self.session.commit()
            self.session.refresh(run)
            return run
        except Exception as exc:
            run.status = QuantBacktestStatus.FAILED
            run.error_message = str(exc)[:1000]
            run.finished_at = datetime.now(UTC)
            self.session.commit()
            raise

    def _simulate(
        self,
        run: QuantBacktestRun,
        dates: list[date],
        config: QuantStrategyConfig,
    ) -> None:
        cash = Decimal(run.initial_cash)
        positions: dict[str, Position] = {}
        equity_values: list[Decimal] = []
        closed_pnls: list[Decimal] = []
        traded_value = Decimal("0")
        peak = Decimal(run.initial_cash)
        max_drawdown = 0.0
        previous_equity = Decimal(run.initial_cash)

        for index, trade_date in enumerate(dates):
            signal_date = dates[index - 1] if index > 0 else None
            if signal_date is not None:
                cash, value, pnls = self._process_sells(
                    run, trade_date, positions, cash, config
                )
                traded_value += value
                closed_pnls.extend(pnls)
                if index % max(1, config.rebalance_interval) == 0:
                    targets = self._select_targets(signal_date, config)
                    cash, value = self._process_buys(
                        run, trade_date, targets, positions, cash, previous_equity, config
                    )
                    traded_value += value

            market_value = self._market_value(positions, trade_date)
            equity = cash + market_value
            previous_equity = equity
            if equity > peak:
                peak = equity
            drawdown = float((peak - equity) / peak) if peak else 0.0
            max_drawdown = max(max_drawdown, drawdown)
            equity_values.append(equity)
            self.session.add(
                QuantBacktestEquityPoint(
                    run_id=run.id,
                    trade_date=trade_date,
                    cash=_money(cash),
                    market_value=_money(market_value),
                    equity=_money(equity),
                    drawdown=drawdown,
                    position_count=len(positions),
                )
            )

        final_equity = equity_values[-1] if equity_values else Decimal(run.initial_cash)
        returns = self._daily_returns(equity_values)
        run.total_return = float(
            (final_equity - Decimal(run.initial_cash)) / Decimal(run.initial_cash)
        )
        run.annual_return = self._annual_return(run.total_return, len(equity_values))
        run.max_drawdown = max_drawdown
        run.sharpe = self._sharpe(returns)
        sells = len(closed_pnls)
        run.win_rate = sum(1 for pnl in closed_pnls if pnl > 0) / sells if sells else 0.0
        self.session.flush()
        run.trade_count = int(
            self.session.scalar(
                select(func.count()).select_from(QuantBacktestTrade).where(
                    QuantBacktestTrade.run_id == run.id
                )
            )
            or 0
        )
        run.turnover = float(traded_value / Decimal(run.initial_cash)) if run.initial_cash else 0.0

    def _select_targets(
        self,
        signal_date: date,
        config: QuantStrategyConfig,
    ) -> list[tuple[Security, float, dict[str, float]]]:
        rows = self.session.execute(
            select(Security, Bar)
            .join(Bar, Bar.security_id == Security.id)
            .where(Bar.period == "daily")
            .where(Bar.observed_at >= signal_date)
            .where(Bar.observed_at < signal_date + timedelta(days=1))
            .where(Security.status == SecurityStatus.ACTIVE)
        ).all()
        factors_by_code: dict[str, dict[str, float]] = {}
        amount_values: list[tuple[str, float]] = []
        for security, bar in rows:
            if config.exclude_st and security.is_risk_warning:
                continue
            if Decimal(bar.amount) < config.min_amount:
                continue
            if Decimal(bar.close) < config.min_price or Decimal(bar.close) > config.max_price:
                continue
            factors = self._factors_for(security, signal_date, bar)
            if not factors:
                continue
            factors_by_code[security.code] = factors
            amount_values.append((security.code, float(bar.amount)))

        amount_percentiles = _percentiles(amount_values)
        scored: list[tuple[Security, float, dict[str, float]]] = []
        for security, _bar in rows:
            factors = factors_by_code.get(security.code)
            if not factors:
                continue
            factors["amount_rank"] = amount_percentiles.get(security.code, 0.0)
            score = sum(
                factors.get(code, 0.0) * weight
                for code, weight in config.factors.items()
            )
            scored.append((security, score, factors))
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[: max(1, config.top_n)]

    def _factors_for(self, security: Security, signal_date: date, bar: Bar) -> dict[str, float]:
        bars = list(
            self.session.scalars(
                select(Bar)
                .where(Bar.security_id == security.id)
                .where(Bar.period == "daily")
                .where(Bar.observed_at <= signal_date + timedelta(days=1))
                .order_by(Bar.observed_at.desc())
                .limit(25)
            )
        )
        bars.reverse()
        if len(bars) < 20:
            return {}
        closes = [float(item.close) for item in bars]
        highs = [float(item.high) for item in bars]
        lows = [float(item.low) for item in bars]
        volumes = [float(item.volume) for item in bars]
        amounts = [float(item.amount) for item in bars]
        close = closes[-1]
        ma5 = sum(closes[-5:]) / 5
        ma20 = sum(closes[-20:]) / 20
        volume_ma5 = sum(volumes[-5:]) / 5 if sum(volumes[-5:]) else 1
        returns = [
            (closes[index] / closes[index - 1] - 1) if closes[index - 1] else 0.0
            for index in range(1, len(closes))
        ]
        volume_changes = [
            (volumes[index] / volumes[index - 1] - 1) if volumes[index - 1] else 0.0
            for index in range(1, len(volumes))
        ]
        true_ranges = [
            max(
                highs[index] - lows[index],
                abs(highs[index] - closes[index - 1]),
                abs(lows[index] - closes[index - 1]),
            )
            for index in range(1, len(bars))
        ]
        atr14 = sum(true_ranges[-14:]) / min(14, len(true_ranges)) if true_ranges else 0.0
        amount_ma20 = sum(amounts[-20:]) / 20 if sum(amounts[-20:]) else 1
        recent_ma20 = ma20
        past_ma20 = sum(closes[-25:-5]) / 20 if len(closes) >= 25 else ma20
        daily_range = highs[-1] - lows[-1]
        sector_strength = 0.0
        if security.sector:
            sector = self.session.scalar(
                select(SectorSnapshot)
                .where(SectorSnapshot.sector_code == security.sector)
                .where(SectorSnapshot.trade_date == signal_date)
            )
            if sector:
                sector_strength = min(1.0, max(0.0, sector.strength_score / 100))
        return {
            "momentum_5d": (close / closes[-6] - 1) if closes[-6] else 0.0,
            "momentum_20d": (
                (close / closes[-21] - 1)
                if len(closes) > 20 and closes[-21]
                else close / ma20 - 1
            ),
            "ma5_bias": close / ma5 - 1 if ma5 else 0.0,
            "volume_ratio_5": min(3.0, volumes[-1] / volume_ma5) / 3.0,
            "sector_strength": sector_strength,
            "reversal_1d": -returns[-1] if returns else 0.0,
            "low_volatility_20d": _inverse_risk(_stddev(returns[-20:]) * math.sqrt(252)),
            "atr_14": _inverse_risk(atr14 / close if close else 0.0),
            "ma20_slope": recent_ma20 / past_ma20 - 1 if past_ma20 else 0.0,
            "price_volume_corr_10d": _correlation(returns[-10:], volume_changes[-10:]),
            "liquidity_shock": min(3.0, amounts[-1] / amount_ma20) / 3.0,
            "intraday_strength": (close - lows[-1]) / daily_range if daily_range else 0.5,
        }

    def _process_sells(
        self,
        run: QuantBacktestRun,
        trade_date: date,
        positions: dict[str, Position],
        cash: Decimal,
        config: QuantStrategyConfig,
    ) -> tuple[Decimal, Decimal, list[Decimal]]:
        traded = Decimal("0")
        pnls: list[Decimal] = []
        for code, position in list(positions.items()):
            bar = self._bar_for(code, trade_date)
            if bar is None:
                continue
            holding_days = (trade_date - position.entry_date).days
            price = Decimal(bar.open) * Decimal(str(1 - config.slippage_rate))
            return_rate = float((price - position.avg_cost) / position.avg_cost)
            should_sell = (
                holding_days >= config.holding_days
                or return_rate <= -config.stop_loss_pct
                or return_rate >= config.take_profit_pct
            )
            if not should_sell:
                continue
            notional = price * position.quantity
            fee = _money(notional * Decimal(str(config.fee_rate)))
            tax = _money(notional * Decimal(str(config.tax_rate)))
            pnl = _money((price - position.avg_cost) * position.quantity - fee - tax)
            cash += notional - fee - tax
            traded += notional
            pnls.append(pnl)
            reason = "持有期到期"
            if return_rate <= -config.stop_loss_pct:
                reason = "止损"
            elif return_rate >= config.take_profit_pct:
                reason = "止盈"
            self.session.add(
                QuantBacktestTrade(
                    run_id=run.id,
                    trade_date=trade_date,
                    security_code=code,
                    security_name=position.name,
                    side=PaperOrderSide.SELL,
                    quantity=position.quantity,
                    price=_money(price),
                    fee=fee,
                    tax=tax,
                    pnl=pnl,
                    reason=reason,
                    holding_days=holding_days,
                    created_at=datetime.now(UTC),
                )
            )
            del positions[code]
        return cash, traded, pnls

    def _process_buys(
        self,
        run: QuantBacktestRun,
        trade_date: date,
        targets: list[tuple[Security, float, dict[str, float]]],
        positions: dict[str, Position],
        cash: Decimal,
        equity: Decimal,
        config: QuantStrategyConfig,
    ) -> tuple[Decimal, Decimal]:
        traded = Decimal("0")
        slots = max(0, min(config.max_positions, config.top_n) - len(positions))
        if slots <= 0:
            return cash, traded
        budget_per_position = equity * Decimal(str(config.max_position_pct))
        for security, score, factors in targets:
            if slots <= 0:
                break
            if security.code in positions:
                continue
            bar = self._bar_for(security.code, trade_date)
            if bar is None or Decimal(bar.open) <= 0:
                continue
            price = Decimal(bar.open) * Decimal(str(1 + config.slippage_rate))
            quantity = int((min(cash, budget_per_position) / price) // 100 * 100)
            if quantity <= 0:
                continue
            notional = price * quantity
            fee = _money(notional * Decimal(str(config.fee_rate)))
            if notional + fee > cash:
                continue
            cash -= notional + fee
            traded += notional
            positions[security.code] = Position(
                code=security.code,
                name=security.name,
                quantity=quantity,
                avg_cost=_money((notional + fee) / quantity),
                entry_date=trade_date,
            )
            self.session.add(
                QuantBacktestTrade(
                    run_id=run.id,
                    trade_date=trade_date,
                    security_code=security.code,
                    security_name=security.name,
                    side=PaperOrderSide.BUY,
                    quantity=quantity,
                    price=_money(price),
                    fee=fee,
                    tax=Decimal("0"),
                    pnl=Decimal("0"),
                    reason=f"score={score:.4f}; factors={json.dumps(factors, ensure_ascii=False)}",
                    holding_days=0,
                    created_at=datetime.now(UTC),
                )
            )
            slots -= 1
        return cash, traded

    def _market_value(self, positions: dict[str, Position], trade_date: date) -> Decimal:
        total = Decimal("0")
        for code, position in positions.items():
            bar = self._bar_for(code, trade_date)
            if bar:
                total += Decimal(bar.close) * position.quantity
        return total

    def _bar_for(self, code: str, trade_date: date) -> Bar | None:
        security = self.session.scalar(select(Security).where(Security.code == code))
        if security is None:
            return None
        return self.session.scalar(
            select(Bar)
            .where(Bar.security_id == security.id)
            .where(Bar.period == "daily")
            .where(Bar.observed_at >= trade_date)
            .where(Bar.observed_at < trade_date + timedelta(days=1))
            .limit(1)
        )

    def _trade_dates(self, start: date, end: date) -> list[date]:
        rows = self.session.scalars(
            select(func.date(Bar.observed_at))
            .where(Bar.period == "daily")
            .where(Bar.observed_at >= start)
            .where(Bar.observed_at < end + timedelta(days=1))
            .group_by(func.date(Bar.observed_at))
            .order_by(func.date(Bar.observed_at).asc())
        ).all()
        return [_as_date(row) for row in rows]

    def _daily_returns(self, equity_values: list[Decimal]) -> list[float]:
        result: list[float] = []
        for index in range(1, len(equity_values)):
            previous = equity_values[index - 1]
            current = equity_values[index]
            result.append(float((current - previous) / previous) if previous else 0.0)
        return result

    def _annual_return(self, total_return: float, days: int) -> float:
        if days <= 0:
            return 0.0
        return (1 + total_return) ** (252 / days) - 1

    def _sharpe(self, returns: list[float]) -> float:
        if len(returns) < 2:
            return 0.0
        avg = sum(returns) / len(returns)
        variance = sum((item - avg) ** 2 for item in returns) / (len(returns) - 1)
        std = math.sqrt(variance)
        return avg / std * math.sqrt(252) if std else 0.0


def _money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(Decimal("0.0001"))


def _as_date(value: object) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _percentiles(values: list[tuple[str, float]]) -> dict[str, float]:
    ordered = sorted(values, key=lambda item: item[1])
    total = max(1, len(ordered) - 1)
    return {code: index / total for index, (code, _value) in enumerate(ordered)}


def _stddev(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    avg = sum(values) / len(values)
    variance = sum((item - avg) ** 2 for item in values) / (len(values) - 1)
    return math.sqrt(variance)


def _correlation(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or len(left) < 2:
        return 0.0
    left_avg = sum(left) / len(left)
    right_avg = sum(right) / len(right)
    numerator = sum(
        (left[index] - left_avg) * (right[index] - right_avg) for index in range(len(left))
    )
    left_std = math.sqrt(sum((item - left_avg) ** 2 for item in left))
    right_std = math.sqrt(sum((item - right_avg) ** 2 for item in right))
    return numerator / (left_std * right_std) if left_std and right_std else 0.0


def _inverse_risk(value: float) -> float:
    return 1 / (1 + max(0.0, value))
