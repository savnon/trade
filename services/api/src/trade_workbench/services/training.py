from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    Bar,
    Candidate,
    LimitEvent,
    MarketSnapshot,
    Outcome,
    PaperFill,
    PaperOrder,
    PaperOrderSide,
    PaperOrderStatus,
    SectorSnapshot,
    Security,
    SecurityStatus,
    StrategyType,
    TrainingJournalEntry,
    TrainingMode,
    TrainingSession,
    TrainingStatus,
)
from trade_workbench.services.ai_model_config import (
    OpenAICompatibleClient,
    get_enabled_ai_model_config,
)

FEE_RATE = Decimal("0.0003")


class TrainingError(ValueError):
    pass


@dataclass
class ReplayState:
    session: TrainingSession
    bars: list[Bar]
    current_bar: Bar | None
    visible_count: int
    position_market_value: Decimal
    floating_pnl: Decimal
    equity: Decimal
    progress: float


@dataclass
class TrainingStats:
    session_id: int
    security_code: str
    security_name: str
    trade_date: date
    mode: TrainingMode
    status: TrainingStatus
    total_return: float
    realized_pnl: Decimal
    max_drawdown: float
    trade_count: int
    win_rate: float
    profit_loss_ratio: float
    discipline_score: int | None


@dataclass
class EquityCurvePoint:
    bar_index: int
    observed_at: datetime
    close: Decimal
    cash: Decimal
    position_qty: int
    market_value: Decimal
    equity: Decimal
    drawdown: float


@dataclass
class TradeMetric:
    sell_fill_id: int
    opened_bar_index: int
    closed_bar_index: int
    holding_bars: int
    quantity: int
    entry_price: Decimal
    exit_price: Decimal
    pnl: Decimal
    return_rate: float
    r_multiple: float


@dataclass
class TrainingAIReview:
    session_id: int
    summary: str
    repeated_errors: list[str]
    next_plan: list[str]
    execution_score: int


class TrainingService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create_session(
        self,
        security_code: str,
        trade_date: date,
        initial_cash: Decimal,
        mode: TrainingMode,
        source_candidate_id: int | None = None,
    ) -> TrainingSession:
        normalized_code = security_code.strip()
        if not normalized_code and mode == TrainingMode.BLIND:
            security = self._blind_security_for(trade_date)
        else:
            security = self.session.scalar(select(Security).where(Security.code == normalized_code))
        if security is None:
            raise TrainingError("证券不存在，请填写代码；盲练模式可留空自动抽样。")

        bars = self._bars_for(security.id, trade_date)
        if not bars:
            raise TrainingError("该标的在所选日期没有可回放行情")

        current_bar_index = self._start_index_for(bars, trade_date)
        now = datetime.now(UTC)
        training = TrainingSession(
            source_candidate_id=source_candidate_id,
            security_code=security.code,
            security_name=security.name,
            trade_date=trade_date,
            mode=mode,
            status=TrainingStatus.ACTIVE,
            initial_cash=initial_cash,
            cash=initial_cash,
            position_qty=0,
            avg_cost=Decimal("0"),
            realized_pnl=Decimal("0"),
            current_bar_index=current_bar_index,
            started_at=now,
        )
        self.session.add(training)
        self.session.commit()
        self.session.refresh(training)
        return training

    def _blind_security_for(self, trade_date: date) -> Security | None:
        exact_or_future = self.session.scalars(
            select(Security)
            .join(Bar, Bar.security_id == Security.id)
            .where(Security.status == SecurityStatus.ACTIVE)
            .where(Bar.period.in_(self._period_aliases("daily")))
            .where(
                Bar.observed_at
                >= datetime(trade_date.year, trade_date.month, trade_date.day)
            )
            .distinct()
            .order_by(Security.code.asc())
        ).first()
        if exact_or_future is not None:
            return exact_or_future

        return self.session.scalars(
            select(Security)
            .join(Bar, Bar.security_id == Security.id)
            .where(Security.status == SecurityStatus.ACTIVE)
            .where(Bar.period.in_(self._period_aliases("daily")))
            .distinct()
            .order_by(Security.code.asc())
        ).first()

    def create_sessions_from_candidates(
        self,
        trade_date: date,
        strategy_type: StrategyType | None,
        initial_cash: Decimal,
        mode: TrainingMode,
    ) -> tuple[list[TrainingSession], list[dict[str, str]]]:
        statement = select(Candidate).where(Candidate.trade_date == trade_date)
        if strategy_type:
            statement = statement.where(Candidate.strategy_type == strategy_type)

        created: list[TrainingSession] = []
        skipped: list[dict[str, str]] = []
        candidates = self.session.scalars(
            statement.order_by(Candidate.rank.asc(), Candidate.id.asc())
        )
        for candidate in candidates:
            try:
                created.append(
                    self.create_session(
                        candidate.security_code,
                        trade_date,
                        initial_cash,
                        mode,
                        source_candidate_id=candidate.id,
                    )
                )
            except TrainingError as error:
                skipped.append(
                    {
                        "security_code": candidate.security_code,
                        "security_name": candidate.security_name,
                        "reason": str(error),
                    }
                )
        return created, skipped

    def list_sessions(
        self,
        limit: int = 100,
        offset: int = 0,
        security_code: str | None = None,
        trade_date: date | None = None,
        mode: TrainingMode | None = None,
        status: TrainingStatus | None = None,
        tag: str | None = None,
        min_return: float | None = None,
        max_return: float | None = None,
    ) -> list[TrainingSession]:
        statement = (
            select(TrainingSession)
            .order_by(TrainingSession.started_at.desc(), TrainingSession.id.desc())
        )
        if security_code:
            statement = statement.where(TrainingSession.security_code == security_code)
        if trade_date:
            statement = statement.where(TrainingSession.trade_date == trade_date)
        if mode:
            statement = statement.where(TrainingSession.mode == mode)
        if status:
            statement = statement.where(TrainingSession.status == status)
        if tag:
            statement = statement.where(TrainingSession.tags_json.contains(tag))

        sessions = list(self.session.scalars(statement))
        if min_return is not None or max_return is not None:
            filtered: list[TrainingSession] = []
            for training in sessions:
                total_return = self.stats_for(training).total_return
                if min_return is not None and total_return < min_return:
                    continue
                if max_return is not None and total_return > max_return:
                    continue
                filtered.append(training)
            sessions = filtered

        return sessions[offset : offset + limit]

    def get_session(self, session_id: int) -> TrainingSession | None:
        return self.session.get(TrainingSession, session_id)

    def delete_session(self, session_id: int) -> bool:
        training = self.session.get(TrainingSession, session_id)
        if training is None:
            return False
        self.session.execute(delete(PaperFill).where(PaperFill.session_id == session_id))
        self.session.execute(delete(PaperOrder).where(PaperOrder.session_id == session_id))
        self.session.execute(
            delete(TrainingJournalEntry).where(TrainingJournalEntry.session_id == session_id)
        )
        self.session.delete(training)
        self.session.commit()
        return True

    def delete_all_sessions(self) -> int:
        session_ids = list(self.session.scalars(select(TrainingSession.id)))
        if not session_ids:
            return 0
        self.session.execute(delete(PaperFill).where(PaperFill.session_id.in_(session_ids)))
        self.session.execute(delete(PaperOrder).where(PaperOrder.session_id.in_(session_ids)))
        self.session.execute(
            delete(TrainingJournalEntry).where(TrainingJournalEntry.session_id.in_(session_ids))
        )
        self.session.execute(delete(TrainingSession).where(TrainingSession.id.in_(session_ids)))
        self.session.commit()
        return len(session_ids)

    def replay(self, session_id: int, period: str = "daily") -> ReplayState:
        training = self._require_session(session_id)
        security = self.session.scalar(
            select(Security).where(Security.code == training.security_code)
        )
        if security is None:
            raise TrainingError("训练标的不存在")

        bars = self._bars_for(security.id, training.trade_date, period)
        current_bar = bars[training.current_bar_index] if bars else None
        visible_count = min(training.current_bar_index + 1, len(bars))
        price = Decimal(current_bar.close) if current_bar else Decimal("0")
        position_market_value = self._money(price * Decimal(training.position_qty))
        floating_pnl = self._money(
            (price - Decimal(training.avg_cost)) * Decimal(training.position_qty)
        )
        equity = self._money(Decimal(training.cash) + position_market_value)
        progress = (visible_count / len(bars)) if bars else 0.0
        return ReplayState(
            session=training,
            bars=bars[:visible_count],
            current_bar=current_bar,
            visible_count=visible_count,
            position_market_value=position_market_value,
            floating_pnl=floating_pnl,
            equity=equity,
            progress=progress,
        )

    def step(self, session_id: int, step: int, period: str = "daily") -> TrainingSession:
        training = self._require_active_session(session_id)
        security = self.session.scalar(
            select(Security).where(Security.code == training.security_code)
        )
        if security is None:
            raise TrainingError("训练标的不存在")

        bars = self._bars_for(security.id, training.trade_date, period)
        if not bars:
            raise TrainingError("该训练没有可回放行情")

        next_index = max(0, min(training.current_bar_index + step, len(bars) - 1))
        training.current_bar_index = next_index
        self.session.commit()
        self.session.refresh(training)
        return training

    def place_order(
        self,
        session_id: int,
        side: PaperOrderSide,
        quantity: int,
        order_type: str,
        limit_price: Decimal | None,
        reason: str,
        period: str = "daily",
    ) -> PaperOrder:
        if quantity <= 0:
            raise TrainingError("下单数量必须大于 0")

        training = self._require_active_session(session_id)
        current_bar = self.replay(session_id, period).current_bar
        if current_bar is None:
            raise TrainingError("当前没有可成交行情")

        price = Decimal(limit_price or current_bar.close)
        now = datetime.now(UTC)
        order = PaperOrder(
            session_id=training.id,
            side=side,
            quantity=quantity,
            order_type=order_type,
            limit_price=limit_price,
            status=PaperOrderStatus.FILLED,
            bar_index=training.current_bar_index,
            submitted_at=now,
            reason=reason,
            rejection_reason="",
        )
        self.session.add(order)
        self.session.flush()

        fee = self._money(price * Decimal(quantity) * FEE_RATE)
        if side == PaperOrderSide.BUY:
            self._apply_buy(training, quantity, price, fee, order, now)
        else:
            self._apply_sell(training, quantity, price, fee, order, now)

        self.session.commit()
        self.session.refresh(order)
        return order

    def add_journal(
        self,
        session_id: int,
        entry_type: str,
        content: str,
        tags: list[str],
    ) -> TrainingJournalEntry:
        training = self._require_session(session_id)
        if not content.strip():
            raise TrainingError("日志内容不能为空")

        entry = TrainingJournalEntry(
            session_id=training.id,
            bar_index=training.current_bar_index,
            entry_type=entry_type,
            content=content.strip(),
            tags_json=json.dumps(tags, ensure_ascii=False),
            created_at=datetime.now(UTC),
        )
        self.session.add(entry)
        self.session.commit()
        self.session.refresh(entry)
        return entry

    def finish(
        self,
        session_id: int,
        review_notes: str,
        tags: list[str],
        discipline_score: int | None,
    ) -> TrainingSession:
        training = self._require_active_session(session_id)
        if discipline_score is not None and not 0 <= discipline_score <= 100:
            raise TrainingError("纪律评分必须在 0 到 100 之间")

        training.status = TrainingStatus.FINISHED
        training.review_notes = review_notes
        training.tags_json = json.dumps(tags, ensure_ascii=False)
        training.discipline_score = discipline_score
        training.finished_at = datetime.now(UTC)
        self.session.commit()
        self.session.refresh(training)
        return training

    def stats(
        self,
        limit: int = 100,
        security_code: str | None = None,
        trade_date: date | None = None,
        mode: TrainingMode | None = None,
        status: TrainingStatus | None = None,
        tag: str | None = None,
        min_return: float | None = None,
        max_return: float | None = None,
    ) -> list[TrainingStats]:
        sessions = self.list_sessions(
            limit=limit,
            security_code=security_code,
            trade_date=trade_date,
            mode=mode,
            status=status,
            tag=tag,
            min_return=min_return,
            max_return=max_return,
        )
        return [self.stats_for(session) for session in sessions]

    def stats_for(self, training: TrainingSession) -> TrainingStats:
        replay = self.replay(training.id)
        total_return = 0.0
        if Decimal(training.initial_cash) > 0:
            total_return = float(
                (replay.equity - Decimal(training.initial_cash))
                / Decimal(training.initial_cash)
            )

        sell_fills = [fill for fill in training.fills if fill.side == PaperOrderSide.SELL]
        wins = [fill for fill in sell_fills if Decimal(fill.pnl) > 0]
        losses = [abs(Decimal(fill.pnl)) for fill in sell_fills if Decimal(fill.pnl) < 0]
        profits = [Decimal(fill.pnl) for fill in wins]
        avg_profit = sum(profits, Decimal("0")) / len(profits) if profits else Decimal("0")
        avg_loss = sum(losses, Decimal("0")) / len(losses) if losses else Decimal("0")
        profit_loss_ratio = float(avg_profit / avg_loss) if avg_loss > 0 else float(avg_profit)
        win_rate = len(wins) / len(sell_fills) if sell_fills else 0.0

        return TrainingStats(
            session_id=training.id,
            security_code=training.security_code,
            security_name=training.security_name,
            trade_date=training.trade_date,
            mode=training.mode,
            status=training.status,
            total_return=total_return,
            realized_pnl=Decimal(training.realized_pnl),
            max_drawdown=self._max_drawdown(training),
            trade_count=len(training.fills),
            win_rate=win_rate,
            profit_loss_ratio=profit_loss_ratio,
            discipline_score=training.discipline_score,
        )

    def equity_curve(self, session_id: int) -> list[EquityCurvePoint]:
        training = self._require_session(session_id)
        security = self.session.scalar(
            select(Security).where(Security.code == training.security_code)
        )
        if security is None:
            raise TrainingError("训练标的不存在")
        bars = self._bars_for(security.id, training.trade_date)
        bars = bars[: training.current_bar_index + 1]
        if not bars:
            return []

        cash = Decimal(training.initial_cash)
        qty = 0
        fills_by_bar: dict[int, list[PaperFill]] = {}
        for fill in training.fills:
            fills_by_bar.setdefault(fill.order.bar_index, []).append(fill)

        peak = Decimal(training.initial_cash)
        points: list[EquityCurvePoint] = []
        for bar_index, bar in enumerate(bars):
            for fill in fills_by_bar.get(bar_index, []):
                notional = Decimal(fill.price) * Decimal(fill.quantity)
                if fill.side == PaperOrderSide.BUY:
                    cash = self._money(cash - notional - Decimal(fill.fee))
                    qty += fill.quantity
                else:
                    cash = self._money(cash + notional - Decimal(fill.fee))
                    qty -= fill.quantity

            market_value = self._money(Decimal(bar.close) * Decimal(qty))
            equity = self._money(cash + market_value)
            peak = max(peak, equity)
            drawdown = float((peak - equity) / peak) if peak > 0 else 0.0
            points.append(
                EquityCurvePoint(
                    bar_index=bar_index,
                    observed_at=bar.observed_at,
                    close=Decimal(bar.close),
                    cash=cash,
                    position_qty=qty,
                    market_value=market_value,
                    equity=equity,
                    drawdown=drawdown,
                )
            )
        return points

    def trade_metrics(self, session_id: int) -> list[TradeMetric]:
        training = self._require_session(session_id)
        open_lots: list[dict[str, Decimal | int]] = []
        metrics: list[TradeMetric] = []
        fills = sorted(training.fills, key=lambda fill: (fill.order.bar_index, fill.id))
        for fill in fills:
            if fill.side == PaperOrderSide.BUY:
                open_lots.append(
                    {
                        "quantity": fill.quantity,
                        "price": Decimal(fill.price),
                        "bar_index": fill.order.bar_index,
                    }
                )
                continue

            remaining = fill.quantity
            while remaining > 0 and open_lots:
                lot = open_lots[0]
                lot_qty = int(lot["quantity"])
                close_qty = min(remaining, lot_qty)
                entry_price = Decimal(lot["price"])
                exit_price = Decimal(fill.price)
                pnl = self._money((exit_price - entry_price) * Decimal(close_qty))
                notional = entry_price * Decimal(close_qty)
                initial_risk = notional * Decimal("0.02")
                opened_bar_index = int(lot["bar_index"])
                closed_bar_index = fill.order.bar_index
                metrics.append(
                    TradeMetric(
                        sell_fill_id=fill.id,
                        opened_bar_index=opened_bar_index,
                        closed_bar_index=closed_bar_index,
                        holding_bars=max(0, closed_bar_index - opened_bar_index),
                        quantity=close_qty,
                        entry_price=entry_price,
                        exit_price=exit_price,
                        pnl=pnl,
                        return_rate=float(pnl / notional) if notional > 0 else 0.0,
                        r_multiple=float(pnl / initial_risk) if initial_risk > 0 else 0.0,
                    )
                )
                remaining -= close_qty
                if close_qty == lot_qty:
                    open_lots.pop(0)
                else:
                    lot["quantity"] = lot_qty - close_qty
        return metrics

    def ai_review(self, session_id: int) -> TrainingAIReview:
        training = self._require_session(session_id)
        stats = self.stats_for(training)
        metrics = self.trade_metrics(session_id)
        replay = self.replay(session_id)
        tags = self._json_list(training.tags_json)
        journal_tags: list[str] = []
        for entry in training.journal_entries:
            journal_tags.extend(self._json_list(entry.tags_json))

        visible_bars = replay.bars
        start_bar = visible_bars[0] if visible_bars else None
        end_bar = replay.current_bar
        start_close = Decimal(start_bar.close) if start_bar else Decimal("0")
        end_close = Decimal(end_bar.close) if end_bar else Decimal("0")
        range_return = (
            (end_close - start_close) / start_close if start_close > 0 else Decimal("0")
        )
        high_price = max((Decimal(bar.high) for bar in visible_bars), default=Decimal("0"))
        low_price = min((Decimal(bar.low) for bar in visible_bars), default=Decimal("0"))
        buy_fills = [fill for fill in training.fills if fill.side == PaperOrderSide.BUY]
        sell_fills = [fill for fill in training.fills if fill.side == PaperOrderSide.SELL]
        buy_text = "没有买入记录"
        if buy_fills:
            buy_text = "；".join(
                f"{fill.quantity}股@{Decimal(fill.price):.2f}，费用{Decimal(fill.fee):.2f}"
                for fill in buy_fills
            )
        sell_text = "没有卖出记录"
        if sell_fills:
            sell_text = "；".join(
                f"{fill.quantity}股@{Decimal(fill.price):.2f}，PnL {Decimal(fill.pnl):.2f}"
                for fill in sell_fills
            )
        trend_text = "震荡"
        if range_return > Decimal("0.03"):
            trend_text = "上涨"
        elif range_return < Decimal("-0.03"):
            trend_text = "下跌"

        repeated_errors: list[str] = []
        if stats.trade_count == 0:
            repeated_errors.append("没有完成任何交易，训练样本无法评估执行质量")
        if stats.max_drawdown > 0.03:
            repeated_errors.append("训练过程中回撤偏大，需要降低单笔仓位或提前止损")
        if stats.win_rate < 0.4 and metrics:
            repeated_errors.append("平仓胜率偏低，需要复查入场条件是否过宽")
        if any(metric.r_multiple < -1 for metric in metrics):
            repeated_errors.append("存在超过 1R 的亏损交易，止损纪律需要加强")
        for tag in sorted(set(tags + journal_tags)):
            if tag in {"冲动交易", "未按计划", "过早卖出", "过晚止损", "仓位过重"}:
                repeated_errors.append(f"日志多次标记“{tag}”，需要作为下一轮重点纠偏")

        if not repeated_errors:
            repeated_errors.append("未发现显著重复错误，下一轮应继续扩大样本验证稳定性")

        next_plan = [
            "下一轮至少完成 5 个同类样本，保持相同入场规则",
            "每笔交易下单前写入理由，平仓后记录是否遵守计划",
            "单笔亏损达到预设风险时停止扩大仓位",
        ]
        if stats.total_return < 0:
            next_plan.insert(0, "先降低仓位，优先修复亏损来源而不是追求收益")
        if stats.win_rate > 0 and stats.profit_loss_ratio < 1:
            next_plan.append("重点提高盈亏比：盈利单分批止盈，亏损单更快退出")

        execution_score = training.discipline_score
        if execution_score is None:
            execution_score = max(0, min(100, 70 + int(stats.total_return * 1000)))
            execution_score -= min(30, int(stats.max_drawdown * 500))

        summary = (
            f"{training.security_name} {training.trade_date} 训练完成："
            f"收益率 {stats.total_return:.2%}，交易 {stats.trade_count} 笔，"
            f"胜率 {stats.win_rate:.2%}，最大回撤 {stats.max_drawdown:.2%}。"
        )
        total_profit = replay.equity - Decimal(training.initial_cash)
        summary = (
            f"{training.security_name}({training.security_code}) 本次训练区间为 "
            f"{start_bar.observed_at.date() if start_bar else training.trade_date} 至 "
            f"{end_bar.observed_at.date() if end_bar else training.trade_date}，"
            f"区间走势偏{trend_text}，首尾涨跌幅 {range_return:.2%}，"
            f"最高 {high_price:.2f}、最低 {low_price:.2f}。"
            f"买入情况：{buy_text}。卖出情况：{sell_text}。"
            f"账户结果：总收益 {total_profit:.2f}，收益率 {stats.total_return:.2%}，"
            f"交易 {stats.trade_count} 笔，胜率 {stats.win_rate:.2%}，"
            f"最大回撤 {stats.max_drawdown:.2%}。"
            f"综合判断：本次复盘应重点对照买入时点是否处于趋势延续阶段、"
            f"卖出是否兑现计划，以及手续费和仓位对最终收益的影响。"
        )
        config = get_enabled_ai_model_config(self.session)
        if config is None:
            raise TrainingError("请先在配置页面启用AI模型并填写API Key，AI分析需要真实调用大模型。")

        prompt = self._ai_review_prompt(
            training=training,
            replay=replay,
            stats=stats,
            metrics=metrics,
            summary_seed=summary,
            repeated_errors=repeated_errors,
            next_plan=next_plan,
        )
        try:
            content = OpenAICompatibleClient.from_config(config).analyze(prompt)
            review = self._parse_ai_review_response(content, training.id)
        except Exception as exc:
            raise TrainingError(f"AI分析调用失败：{str(exc)[:300]}") from exc

        return review

    def _ai_review_prompt(
        self,
        *,
        training: TrainingSession,
        replay: ReplayState,
        stats: TrainingStats,
        metrics: list[TradeMetric],
        summary_seed: str,
        repeated_errors: list[str],
        next_plan: list[str],
    ) -> str:
        bars = replay.bars[-160:]
        payload = {
            "task": (
                "你是真实AI分析引擎。请基于下面训练数据，分析整段股票走势、"
                "买入卖出行为、收益来源、风险和下一步改进。"
            ),
            "output_schema": {
                "summary": "一段中文综合分析，必须包含走势、买入、卖出、收益、风险判断",
                "repeated_errors": ["问题或风险点，2到5条"],
                "next_plan": ["下一轮训练改进计划，3到6条"],
                "execution_score": "0到100整数",
            },
            "rules": [
                "只返回合法JSON，不要Markdown代码块。",
                "不要编造未提供的数据。",
                "A股红涨绿跌，买入和卖出都按训练K线收盘价成交。",
            ],
            "session": {
                "id": training.id,
                "security_code": training.security_code,
                "security_name": training.security_name,
                "trade_date": str(training.trade_date),
                "status": str(training.status),
                "initial_cash": str(training.initial_cash),
                "cash": str(training.cash),
                "position_qty": training.position_qty,
                "avg_cost": str(training.avg_cost),
                "realized_pnl": str(training.realized_pnl),
                "current_bar_index": training.current_bar_index,
                "review_notes": training.review_notes,
            },
            "replay": {
                "current_date": replay.current_bar.observed_at.date().isoformat()
                if replay.current_bar
                else None,
                "current_close": str(replay.current_bar.close) if replay.current_bar else None,
                "visible_count": replay.visible_count,
                "position_market_value": str(replay.position_market_value),
                "floating_pnl": str(replay.floating_pnl),
                "equity": str(replay.equity),
                "progress": replay.progress,
            },
            "stats": {
                "total_return": stats.total_return,
                "realized_pnl": str(stats.realized_pnl),
                "max_drawdown": stats.max_drawdown,
                "trade_count": stats.trade_count,
                "win_rate": stats.win_rate,
                "profit_loss_ratio": stats.profit_loss_ratio,
                "discipline_score": stats.discipline_score,
            },
            "orders": [
                {
                    "side": str(order.side),
                    "quantity": order.quantity,
                    "bar_index": order.bar_index,
                    "reason": order.reason,
                    "status": str(order.status),
                }
                for order in training.orders
            ],
            "fills": [
                {
                    "side": str(fill.side),
                    "quantity": fill.quantity,
                    "price": str(fill.price),
                    "fee": str(fill.fee),
                    "pnl": str(fill.pnl),
                    "bar_index": fill.order.bar_index,
                }
                for fill in training.fills
            ],
            "trade_metrics": [
                {
                    "quantity": metric.quantity,
                    "entry_price": str(metric.entry_price),
                    "exit_price": str(metric.exit_price),
                    "holding_bars": metric.holding_bars,
                    "pnl": str(metric.pnl),
                    "return_rate": metric.return_rate,
                    "r_multiple": metric.r_multiple,
                }
                for metric in metrics
            ],
            "bars": [
                {
                    "date": bar.observed_at.date().isoformat(),
                    "open": str(bar.open),
                    "high": str(bar.high),
                    "low": str(bar.low),
                    "close": str(bar.close),
                    "volume": str(bar.volume),
                }
                for bar in bars
            ],
            "local_observation_seed": {
                "summary": summary_seed,
                "repeated_errors": repeated_errors,
                "next_plan": next_plan,
            },
        }
        return json.dumps(payload, ensure_ascii=False)

    def _parse_ai_review_response(self, content: str, session_id: int) -> TrainingAIReview:
        text = content.strip()
        if text.startswith("```"):
            lines = [line for line in text.splitlines() if not line.strip().startswith("```")]
            text = "\n".join(lines).strip()
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start : end + 1]
        payload = json.loads(text)
        summary = str(payload.get("summary") or "").strip()
        if not summary:
            raise ValueError("AI response missing summary")

        repeated_errors = payload.get("repeated_errors") or []
        next_plan = payload.get("next_plan") or []
        if not isinstance(repeated_errors, list):
            repeated_errors = [str(repeated_errors)]
        if not isinstance(next_plan, list):
            next_plan = [str(next_plan)]
        execution_score = int(payload.get("execution_score") or 0)

        return TrainingAIReview(
            session_id=session_id,
            summary=summary[:2000],
            repeated_errors=[str(item).strip() for item in repeated_errors if str(item).strip()][
                :8
            ],
            next_plan=[str(item).strip() for item in next_plan if str(item).strip()][:8],
            execution_score=max(0, min(100, execution_score)),
        )

    def writeback_to_candidate(self, session_id: int) -> Outcome:
        training = self._require_session(session_id)
        candidate = self._candidate_for_training(training)
        if candidate is None:
            raise TrainingError("训练会话没有可回写的候选来源")

        stats = self.stats_for(training)
        existing = self.session.scalar(
            select(Outcome)
            .where(Outcome.candidate_id == candidate.id)
            .where(Outcome.t_label == "TRAIN")
        )
        if existing is None:
            existing = Outcome(
                candidate_id=candidate.id,
                check_date=training.trade_date,
                t_label="TRAIN",
                created_at=datetime.now(UTC),
            )
            self.session.add(existing)

        train_return = Decimal(str(stats.total_return * 100)).quantize(Decimal("0.0001"))
        existing.open_return = train_return
        existing.high_return = train_return
        existing.close_return = train_return
        existing.is_tradable = stats.trade_count > 0
        self.session.commit()
        self.session.refresh(existing)
        return existing

    def market_attribution(self, session_id: int) -> dict[str, object]:
        training = self._require_session(session_id)
        snapshot = self.session.get(MarketSnapshot, training.trade_date)
        limit_event = self.session.scalar(
            select(LimitEvent)
            .where(LimitEvent.security_code == training.security_code)
            .where(LimitEvent.trade_date == training.trade_date)
        )
        sector = None
        if limit_event and limit_event.sector_code:
            sector = self.session.scalar(
                select(SectorSnapshot)
                .where(SectorSnapshot.sector_code == limit_event.sector_code)
                .where(SectorSnapshot.trade_date == training.trade_date)
            )
        return {
            "session_id": training.id,
            "market_emotion": snapshot.emotion if snapshot else None,
            "limit_up_count": snapshot.limit_up_count if snapshot else None,
            "limit_down_count": snapshot.limit_down_count if snapshot else None,
            "broken_board_count": snapshot.broken_board_count if snapshot else None,
            "max_streak": snapshot.max_streak if snapshot else None,
            "sector_code": limit_event.sector_code if limit_event else None,
            "sector_tier": sector.tier if sector else None,
            "sector_strength_score": sector.strength_score if sector else None,
            "summary": self._attribution_summary(training, snapshot, sector),
        }

    def _candidate_for_training(self, training: TrainingSession) -> Candidate | None:
        if training.source_candidate_id:
            return self.session.get(Candidate, training.source_candidate_id)
        return self.session.scalar(
            select(Candidate)
            .where(Candidate.security_code == training.security_code)
            .where(Candidate.trade_date == training.trade_date)
            .order_by(Candidate.rank.asc(), Candidate.id.asc())
        )

    def _attribution_summary(
        self,
        training: TrainingSession,
        snapshot: MarketSnapshot | None,
        sector: SectorSnapshot | None,
    ) -> str:
        if snapshot is None:
            return "该训练日缺少市场快照，暂不能做市场情绪归因。"
        sector_text = "无板块快照"
        if sector is not None:
            sector_text = f"板块强度 {sector.strength_score:.1f}，梯队 {sector.tier}"
        return (
            f"{training.trade_date} 市场情绪 {snapshot.emotion}，"
            f"涨停 {snapshot.limit_up_count}，跌停 {snapshot.limit_down_count}，"
            f"炸板 {snapshot.broken_board_count}；{sector_text}。"
        )

    def _apply_buy(
        self,
        training: TrainingSession,
        quantity: int,
        price: Decimal,
        fee: Decimal,
        order: PaperOrder,
        now: datetime,
    ) -> None:
        gross = price * Decimal(quantity)
        total_cost = self._money(gross + fee)
        if Decimal(training.cash) < total_cost:
            raise TrainingError("现金不足")

        previous_cost = Decimal(training.avg_cost) * Decimal(training.position_qty)
        next_qty = training.position_qty + quantity
        training.avg_cost = self._cost((previous_cost + gross + fee) / Decimal(next_qty))
        training.position_qty = next_qty
        training.cash = self._money(Decimal(training.cash) - total_cost)
        self.session.add(
            PaperFill(
                session_id=training.id,
                order_id=order.id,
                side=PaperOrderSide.BUY,
                quantity=quantity,
                price=price,
                fee=fee,
                pnl=Decimal("0"),
                filled_at=now,
            )
        )

    def _apply_sell(
        self,
        training: TrainingSession,
        quantity: int,
        price: Decimal,
        fee: Decimal,
        order: PaperOrder,
        now: datetime,
    ) -> None:
        if training.position_qty < quantity:
            raise TrainingError("持仓不足")

        gross = price * Decimal(quantity)
        pnl = self._money((price - Decimal(training.avg_cost)) * Decimal(quantity) - fee)
        training.cash = self._money(Decimal(training.cash) + gross - fee)
        training.position_qty -= quantity
        if training.position_qty == 0:
            training.avg_cost = Decimal("0")
        training.realized_pnl = self._money(Decimal(training.realized_pnl) + pnl)
        self.session.add(
            PaperFill(
                session_id=training.id,
                order_id=order.id,
                side=PaperOrderSide.SELL,
                quantity=quantity,
                price=price,
                fee=fee,
                pnl=pnl,
                filled_at=now,
            )
        )

    def _max_drawdown(self, training: TrainingSession) -> float:
        security = self.session.scalar(
            select(Security).where(Security.code == training.security_code)
        )
        if security is None:
            return 0.0
        bars = self._bars_for(security.id, training.trade_date)
        if not bars:
            return 0.0

        peak = Decimal(training.initial_cash)
        worst = Decimal("0")
        cash = Decimal(training.initial_cash)
        qty = 0
        avg_cost = Decimal("0")
        fills_by_time = sorted(training.fills, key=lambda fill: fill.filled_at)
        fill_index = 0
        for bar_index, bar in enumerate(bars[: training.current_bar_index + 1]):
            while fill_index < len(fills_by_time):
                fill = fills_by_time[fill_index]
                order = fill.order
                if order.bar_index != bar_index:
                    break
                if fill.side == PaperOrderSide.BUY:
                    cash -= Decimal(fill.price) * Decimal(fill.quantity) + Decimal(fill.fee)
                    previous_cost = avg_cost * Decimal(qty)
                    qty += fill.quantity
                    avg_cost = (
                        previous_cost + Decimal(fill.price) * Decimal(fill.quantity)
                    ) / Decimal(qty)
                else:
                    cash += Decimal(fill.price) * Decimal(fill.quantity) - Decimal(fill.fee)
                    qty -= fill.quantity
                    if qty == 0:
                        avg_cost = Decimal("0")
                fill_index += 1

            equity = cash + Decimal(bar.close) * Decimal(qty)
            peak = max(peak, equity)
            if peak > 0:
                worst = min(worst, (equity - peak) / peak)
        return float(abs(worst))

    def _bars_for(self, security_id: int, trade_date: date, period: str = "daily") -> list[Bar]:
        periods = self._period_aliases(period)
        end_at = datetime(
            trade_date.year,
            trade_date.month,
            trade_date.day,
            23,
            59,
            59,
        )

        if period in {"daily", "1d", "D"}:
            history = (
                select(Bar)
                .where(Bar.security_id == security_id)
                .where(Bar.period.in_(periods))
                .order_by(Bar.observed_at.asc(), Bar.id.asc())
            )
            return list(self.session.scalars(history))

        start_at = datetime(trade_date.year, trade_date.month, trade_date.day)
        statement = (
            select(Bar)
            .where(Bar.security_id == security_id)
            .where(Bar.period.in_(periods))
            .where(Bar.observed_at >= start_at)
            .where(Bar.observed_at < end_at)
            .order_by(Bar.observed_at.asc(), Bar.id.asc())
        )
        bars = list(self.session.scalars(statement))
        if bars:
            return bars

        fallback = (
            select(Bar)
            .where(Bar.security_id == security_id)
            .where(Bar.period.in_(periods))
            .order_by(Bar.observed_at.asc(), Bar.id.asc())
        )
        return list(self.session.scalars(fallback))

    def _start_index_for(self, bars: list[Bar], trade_date: date) -> int:
        for index, bar in enumerate(bars):
            if bar.observed_at.date() >= trade_date:
                return index
        return max(0, len(bars) - 1)

    def _period_aliases(self, period: str) -> tuple[str, ...]:
        aliases = {
            "daily": ("daily", "1d", "D"),
            "1d": ("daily", "1d", "D"),
            "60m": ("60m", "60min", "1h"),
            "15m": ("15m", "15min"),
            "5m": ("5m", "5min"),
        }
        return aliases.get(period, (period,))

    def _require_session(self, session_id: int) -> TrainingSession:
        training = self.get_session(session_id)
        if training is None:
            raise TrainingError("训练会话不存在")
        return training

    def _require_active_session(self, session_id: int) -> TrainingSession:
        training = self._require_session(session_id)
        if training.status != TrainingStatus.ACTIVE:
            raise TrainingError("训练会话已结束")
        return training

    def _money(self, value: Decimal) -> Decimal:
        return value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    def _cost(self, value: Decimal) -> Decimal:
        return value.quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)

    def _json_list(self, value: str) -> list[str]:
        try:
            parsed: object = json.loads(value)
        except json.JSONDecodeError:
            return []
        if not isinstance(parsed, list):
            return []
        return [str(item) for item in parsed]
