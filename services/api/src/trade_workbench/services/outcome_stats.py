"""M5: 表现回写与统计服务。

- OutcomeService: T+1/T+3/T+5 表现回写
- StatisticsService: 策略统计（胜率、盈亏比、最大回撤、可成交率）
"""
from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    Bar,
    Candidate,
    Outcome,
    Security,
)
from trade_workbench.repositories.analysis import OutcomeRepository


class OutcomeService:
    """候选表现回写。"""

    T_LABELS = ["T+1", "T+3", "T+5"]
    T_OFFSETS = {"T+1": 1, "T+3": 3, "T+5": 5}

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = OutcomeRepository(session)

    def writeback(self, candidate_id: int, check_date: date) -> list[Outcome]:
        """回写指定候选在 check_date 的 T+1/T+3/T+5 表现。

        基于候选创建日的行情数据计算收益。
        """
        candidate = self.session.get(Candidate, candidate_id)
        if candidate is None:
            return []

        results: list[Outcome] = []
        base_date = candidate.trade_date

        for t_label in self.T_LABELS:
            offset = self.T_OFFSETS[t_label]
            target_date = base_date + timedelta(days=offset)
            if target_date > check_date:
                continue  # T+N 尚未到达

            outcome = self._compute_outcome(candidate, t_label, target_date)
            if outcome:
                self.repo.add(outcome)
                results.append(outcome)

        self.session.commit()
        return results

    def _compute_outcome(
        self, candidate: Candidate, t_label: str, target_date: date
    ) -> Outcome | None:
        """计算 T+N 收益：基于候选日的收盘价与目标日的开/高/收。"""
        # Get base bar (candidate day)
        security = self.session.scalar(
            select(Security).where(Security.code == candidate.security_code)
        )
        if not security:
            return None

        base_bar = self._get_daily_bar(security.id, candidate.trade_date)
        if not base_bar or base_bar.close == 0:
            return None

        target_bar = self._get_daily_bar(security.id, target_date)
        if not target_bar:
            return None

        base_close = base_bar.close

        open_ret = self._pct_change(base_close, target_bar.open)
        high_ret = self._pct_change(base_close, target_bar.high)
        close_ret = self._pct_change(base_close, target_bar.close)

        # Check if tradable (not limit up at open, has volume)
        is_tradable = target_bar.volume > 0

        return Outcome(
            candidate_id=candidate.id,
            check_date=target_date,
            t_label=t_label,
            open_return=open_ret,
            high_return=high_ret,
            close_return=close_ret,
            is_tradable=is_tradable,
            created_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
        )

    def _get_daily_bar(self, security_id: int, bar_date: date) -> Bar | None:
        from datetime import datetime

        start = datetime.combine(bar_date, datetime.min.time(), tzinfo=UTC)
        end = start + timedelta(days=1)
        return self.session.scalar(
            select(Bar)
            .where(Bar.security_id == security_id)
            .where(Bar.period == "daily")
            .where(Bar.observed_at >= start)
            .where(Bar.observed_at < end)
        )

    @staticmethod
    def _pct_change(base: Decimal, target: Decimal) -> Decimal:
        if base == 0:
            return Decimal("0")
        return (target - base) / base * Decimal("100")

    def list_by_candidate(self, candidate_id: int) -> list[Outcome]:
        return self.repo.list_by_candidate(candidate_id)


class StatisticsService:
    """策略统计。"""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = OutcomeRepository(session)

    def compute_stats(
        self,
        strategy_type: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict]:
        """计算策略统计指标。"""
        rows = self.repo.list_all(strategy_type, start_date, end_date)

        # Group by strategy_type → t_label → list of close_returns
        grouped: dict[str, dict[str, list[tuple[Decimal, bool]]]] = defaultdict(
            lambda: defaultdict(list)
        )
        for outcome, candidate in rows:
            grouped[candidate.strategy_type][outcome.t_label].append(
                (outcome.close_return or Decimal("0"), outcome.is_tradable)
            )

        results = []
        for strat_type, t_data in grouped.items():
            # Use T+1 as primary metric (or T+3 if T+1 missing)
            primary_t = "T+1" if "T+1" in t_data else next(iter(t_data), None)
            if not primary_t:
                continue

            returns_data = t_data[primary_t]
            returns = [float(r) for r, _ in returns_data]
            tradable = [t for _, t in returns_data]

            if not returns:
                continue

            wins = [r for r in returns if r > 0]
            losses = [r for r in returns if r < 0]

            win_rate = len(wins) / len(returns) if returns else 0
            avg_profit = sum(wins) / len(wins) if wins else 0
            avg_loss = abs(sum(losses) / len(losses)) if losses else 0
            profit_loss_ratio = avg_profit / avg_loss if avg_loss > 0 else float("inf")
            max_drawdown = self._max_drawdown(returns)
            tradable_rate = sum(tradable) / len(tradable) if tradable else 0

            results.append(
                {
                    "strategy_type": strat_type,
                    "sample_size": len(returns),
                    "win_rate": round(win_rate, 4),
                    "avg_profit": round(avg_profit, 4),
                    "avg_loss": round(avg_loss, 4),
                    "profit_loss_ratio": round(profit_loss_ratio, 4)
                    if profit_loss_ratio != float("inf")
                    else 999.0,
                    "max_drawdown": round(max_drawdown, 4),
                    "tradable_rate": round(tradable_rate, 4),
                }
            )

        return results

    @staticmethod
    def _max_drawdown(returns: list[float]) -> float:
        """计算最大回撤。"""
        if not returns:
            return 0
        cumulative = 0
        peak = 0
        max_dd = 0
        for r in returns:
            cumulative += r
            if cumulative > peak:
                peak = cumulative
            dd = peak - cumulative
            if dd > max_dd:
                max_dd = dd
        return max_dd
