"""M3 策略引擎 — 首板 / 二进三 / 龙头观察策略。

DESIGN.md 5.3-5.6: 规则选股，透明评分，风险否决。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    Candidate,
    CandidateStatus,
    LimitEvent,
    LimitEventType,
    MarketEmotion,
    MarketSnapshot,
    SectorSnapshot,
    Security,
    StrategyRun,
    StrategyType,
    TaskStatus,
    TradePlan,
)

_UTC = UTC


# ========================================================================
# 默认策略定义
# ========================================================================

DEFAULT_STRATEGIES: dict[StrategyType, dict] = {
    StrategyType.FIRST_BOARD: {
        "name": "首板策略",
        "rules": {
            "board": "main",
            "min_price": 3.0,
            "max_price": 100.0,
            "min_amount": 50_000_000,  # 最低成交额 5000万
            "first_touch_before": "10:30",
            "max_open_count": 2,
            "min_turnover": 2.0,
            "no_all_or_nothing": True,  # 排除一字板
            "no_tail_board": True,  # 排除尾盘偷板
        },
        "risk_vetos": [
            "is_risk_warning",
            "is_suspended",
            "no_sector_support",  # 独立无板块支撑
            "all_or_nothing",  # 一字板不可成交
            "tail_board_after_1430",  # 14:30后偷板
        ],
        "weights": {
            "market": 0.10,
            "sector": 0.25,
            "position": 0.20,
            "volume_price": 0.25,
            "catalyst": 0.10,
            "surprise": 0.10,
        },
    },
    StrategyType.TWO_INTO_THREE: {
        "name": "二进三策略",
        "rules": {
            "board": "main",
            "min_price": 5.0,
            "max_price": 60.0,
            "min_amount": 100_000_000,
            "max_open_count": 1,
            "min_board_strength": 0.6,
            "min_sector_rank": 3,
        },
        "risk_vetos": [
            "is_risk_warning",
            "is_suspended",
            "over_high_open",  # 高开过度
            "all_or_nothing",
            "sector_retreat",  # 板块退潮
            "passive_follower",  # 被动跟风
        ],
        "weights": {
            "market": 0.10,
            "sector": 0.30,
            "position": 0.25,
            "volume_price": 0.20,
            "catalyst": 0.10,
            "surprise": 0.05,
        },
    },
    StrategyType.DRAGON_LEADER: {
        "name": "龙头观察策略",
        "rules": {
            "min_board_count": 2,
            "min_sector_limit_up": 3,
            "min_identification": 0.5,
            "min_pioneer_score": 0.4,
        },
        "risk_vetos": [
            "is_risk_warning",
            "is_suspended",
            "over_consensus",  # 高位一致
            "echelon_gap",  # 梯队断层
            "sector_negative_feedback",  # 板块负反馈
            "regulatory_risk",  # 监管风险
        ],
        "weights": {
            "market": 0.05,
            "sector": 0.30,
            "position": 0.30,
            "volume_price": 0.20,
            "catalyst": 0.10,
            "surprise": 0.05,
        },
    },
}


# ========================================================================
# 候选结果
# ========================================================================


@dataclass
class StrategyResult:
    candidates: list[Candidate]
    plans: list[TradePlan]
    run: StrategyRun
    vetos: list[dict] = field(default_factory=list)


# ========================================================================
# StrategyEngine — 统一策略编排
# ========================================================================


class StrategyEngine:
    """编排首板/二进三/龙头观察策略的执行流程。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    def run(
        self,
        strategy_type: StrategyType,
        trade_date: date,
    ) -> StrategyResult:
        """执行指定策略。"""
        config = DEFAULT_STRATEGIES[strategy_type]
        rules = config["rules"]
        risk_vetos = config["risk_vetos"]
        weights = config["weights"]

        existing_ids = list(
            self.session.scalars(
                select(Candidate.id).where(
                    Candidate.trade_date == trade_date,
                    Candidate.strategy_type == strategy_type,
                )
            )
        )
        if existing_ids:
            self.session.execute(
                delete(TradePlan).where(TradePlan.candidate_id.in_(existing_ids))
            )
            self.session.execute(
                delete(Candidate).where(Candidate.id.in_(existing_ids))
            )
            self.session.flush()

        # 创建 run 记录
        strategy_run = StrategyRun(
            strategy_type=strategy_type,
            trade_date=trade_date,
            status=TaskStatus.RUNNING,
            rule_version="1.0.0",
            started_at=datetime.now(_UTC),
            input_snapshot_json=json.dumps({"trade_date": str(trade_date)}),
        )
        self.session.add(strategy_run)
        self.session.flush()

        try:
            # 获取当日涨停事件
            limit_events = list(
                self.session.scalars(
                    select(LimitEvent).where(LimitEvent.trade_date == trade_date)
                ).all()
            )

            # 获取市场快照
            snapshot = self.session.get(MarketSnapshot, trade_date)

            candidates: list[Candidate] = []
            plans: list[TradePlan] = []
            vetos: list[dict] = []

            if strategy_type == StrategyType.FIRST_BOARD:
                candidates, plans, vetos = self._run_first_board(
                    trade_date, limit_events, snapshot, rules, risk_vetos, weights
                )
            elif strategy_type == StrategyType.TWO_INTO_THREE:
                candidates, plans, vetos = self._run_two_into_three(
                    trade_date, limit_events, snapshot, rules, risk_vetos, weights
                )
            elif strategy_type == StrategyType.DRAGON_LEADER:
                candidates, plans, vetos = self._run_dragon_leader(
                    trade_date, limit_events, snapshot, rules, risk_vetos, weights
                )

            # 关联 run + 持久化
            for i, c in enumerate(candidates):
                c.strategy_run_id = strategy_run.id
                c.rank = i + 1
                self.session.add(c)
            self.session.flush()

            for i, p in enumerate(plans):
                if i < len(candidates):
                    p.candidate_id = candidates[i].id
                self.session.add(p)

            strategy_run.status = TaskStatus.SUCCESS
            strategy_run.output_candidate_ids = json.dumps([c.id for c in candidates])
            strategy_run.finished_at = datetime.now(_UTC)

        except Exception as exc:
            strategy_run.status = TaskStatus.FAILED
            strategy_run.error_message = str(exc)
            strategy_run.finished_at = datetime.now(_UTC)
            raise

        self.session.commit()
        return StrategyResult(
            candidates=candidates,
            plans=plans,
            run=strategy_run,
            vetos=vetos,
        )

    # -- 首板策略 --

    def _run_first_board(
        self,
        trade_date: date,
        limit_events: list[LimitEvent],
        snapshot: MarketSnapshot | None,
        rules: dict,
        risk_vetos: list[str],
        weights: dict,
    ) -> tuple[list[Candidate], list[TradePlan], list[dict]]:
        candidates: list[Candidate] = []
        plans: list[TradePlan] = []
        veto_records: list[dict] = []

        first_boards = [
            e for e in limit_events
            if e.event_type == LimitEventType.FIRST_BOARD
        ]

        for evt in first_boards:
            veto = self._apply_vetos(evt, risk_vetos)
            if veto:
                veto_records.append(veto)
                continue

            score = self._score_first_board(evt, snapshot, rules, weights)

            candidate = Candidate(
                security_code=evt.security_code,
                security_name=evt.security_name,
                trade_date=trade_date,
                strategy_type=StrategyType.FIRST_BOARD,
                status=CandidateStatus.ACTIVE,
                inclusion_reason=f"首板涨停, 封板{evt.board_count}板",
                rule_version="1.0.0",
                score_json=json.dumps(score, ensure_ascii=False),
                veto_json=json.dumps([], ensure_ascii=False),
                snapshot_json=json.dumps({
                    "event_type": evt.event_type.value,
                    "board_count": evt.board_count,
                }),
                created_at=datetime.now(_UTC),
            )
            candidates.append(candidate)
            plans.append(
                TradePlan(
                    confirm_conditions=(
                        f"竞价高开{'>3%' if score.get('total', 0) > 60 else '>2%'}"
                        "且量比>2"
                    ),
                    invalidation_conditions="竞价低开>2%或开盘5分钟未翻红",
                    watch_prices_json=json.dumps(["竞价量比>2", "开盘价>昨收"]),
                    risk_notes="首板次日溢价不确定，注意板块持续性",
                    created_at=datetime.now(_UTC),
                )
            )

        return candidates, plans, veto_records

    # -- 二进三策略 --

    def _run_two_into_three(
        self,
        trade_date: date,
        limit_events: list[LimitEvent],
        snapshot: MarketSnapshot | None,
        rules: dict,
        risk_vetos: list[str],
        weights: dict,
    ) -> tuple[list[Candidate], list[TradePlan], list[dict]]:
        candidates: list[Candidate] = []
        plans: list[TradePlan] = []
        veto_records: list[dict] = []

        second_boards = [
            e for e in limit_events
            if e.event_type == LimitEventType.SECOND_BOARD
        ]

        for evt in second_boards:
            veto = self._apply_vetos(evt, risk_vetos)
            if veto:
                veto_records.append(veto)
                continue

            # 评估板块地位
            sector_score = self._eval_sector_position(evt, trade_date)

            score = self._score_two_into_three(evt, snapshot, sector_score, rules, weights)

            candidate = Candidate(
                security_code=evt.security_code,
                security_name=evt.security_name,
                trade_date=trade_date,
                strategy_type=StrategyType.TWO_INTO_THREE,
                status=CandidateStatus.ACTIVE,
                inclusion_reason=f"二板确认, 板块地位{sector_score:.1%}",
                rule_version="1.0.0",
                score_json=json.dumps(score, ensure_ascii=False),
                veto_json=json.dumps([], ensure_ascii=False),
                snapshot_json=json.dumps({
                    "event_type": evt.event_type.value,
                    "board_count": evt.board_count,
                    "sector_position": sector_score,
                }),
                created_at=datetime.now(_UTC),
            )
            candidates.append(candidate)
            plans.append(
                TradePlan(
                    confirm_conditions="竞价高开>3%, 量比>3, 板块内最强",
                    invalidation_conditions="竞价低开, 板块退潮, 被卡位",
                    watch_prices_json=json.dumps(["竞价量比>3", "板块地位确认"]),
                    risk_notes="二进三失败率高, 确认板块带动效应",
                    created_at=datetime.now(_UTC),
                )
            )

        return candidates, plans, veto_records

    # -- 龙头观察策略 --

    def _run_dragon_leader(
        self,
        trade_date: date,
        limit_events: list[LimitEvent],
        snapshot: MarketSnapshot | None,
        rules: dict,
        risk_vetos: list[str],
        weights: dict,
    ) -> tuple[list[Candidate], list[TradePlan], list[dict]]:
        candidates: list[Candidate] = []
        plans: list[TradePlan] = []
        veto_records: list[dict] = []

        # 取得连板≥2的所有标的
        multi_board = [
            e for e in limit_events
            if e.board_count >= rules.get("min_board_count", 2)
        ]

        for evt in multi_board:
            veto = self._apply_vetos(evt, risk_vetos)
            if veto:
                veto_records.append(veto)
                continue

            sector_strength = self._eval_sector_position(evt, trade_date)
            identification = self._eval_identification(evt, trade_date)

            score = self._score_dragon_leader(evt, snapshot, sector_strength, weights)

            role = (
                "绝对龙头" if identification > 0.7
                else "潜在卡位" if identification > 0.4
                else "高位观察"
            )

            candidate = Candidate(
                security_code=evt.security_code,
                security_name=evt.security_name,
                trade_date=trade_date,
                strategy_type=StrategyType.DRAGON_LEADER,
                status=CandidateStatus.ACTIVE,
                inclusion_reason=f"连板{evt.board_count}, 辨识度{identification:.1%}, 角色:{role}",
                rule_version="1.0.0",
                score_json=json.dumps(score, ensure_ascii=False),
                veto_json=json.dumps([], ensure_ascii=False),
                snapshot_json=json.dumps({
                    "event_type": evt.event_type.value,
                    "board_count": evt.board_count,
                    "identification": identification,
                    "role": role,
                }),
                created_at=datetime.now(_UTC),
            )
            candidates.append(candidate)
            plans.append(
                TradePlan(
                    confirm_conditions="板块继续走强, 无高位一致信号, 换手健康",
                    invalidation_conditions="高位分歧加剧, 板块退潮, 监管关注",
                    watch_prices_json=json.dumps(["换手率", "板块强度", "监管消息"]),
                    risk_notes=f"高位{evt.board_count}板, 风险收益比需评估",
                    created_at=datetime.now(_UTC),
                )
            )

        return candidates, plans, veto_records

    # ---- 辅助方法 ----

    def _apply_vetos(self, evt: LimitEvent, veto_list: list[str]) -> dict | None:
        """应用风险否决。返回 veto 描述或 None。"""
        # 风险警示
        if "is_risk_warning" in veto_list:
            sec = self.session.scalar(
                select(Security).where(Security.code == evt.security_code)
            )
            if sec and sec.is_risk_warning:
                return {
                    "security": evt.security_code,
                    "veto": "is_risk_warning",
                    "reason": "风险警示股",
                }
        return None

    def _score_first_board(
        self,
        evt: LimitEvent,
        snapshot: MarketSnapshot | None,
        rules: dict,
        weights: dict,
    ) -> dict:
        """首板六维评分。"""
        scores = {
            "market": self._score_market(snapshot) * weights.get("market", 0.10),
            "sector": self._score_sector(evt) * weights.get("sector", 0.25),
            "position": 60.0 * weights.get("position", 0.20),
            "volume_price": 55.0 * weights.get("volume_price", 0.25),
            "catalyst": 30.0 * weights.get("catalyst", 0.10),
            "surprise": 40.0 * weights.get("surprise", 0.10),
        }
        scores["total"] = round(sum(scores.values()), 1)
        return scores

    def _score_two_into_three(
        self,
        evt: LimitEvent,
        snapshot: MarketSnapshot | None,
        sector_position: float,
        rules: dict,
        weights: dict,
    ) -> dict:
        """二进三评分。"""
        scores = {
            "market": self._score_market(snapshot) * weights.get("market", 0.10),
            "sector": sector_position * 100 * weights.get("sector", 0.30),
            "position": 65.0 * weights.get("position", 0.25),
            "volume_price": 60.0 * weights.get("volume_price", 0.20),
            "catalyst": 35.0 * weights.get("catalyst", 0.10),
            "surprise": 30.0 * weights.get("surprise", 0.05),
        }
        scores["total"] = round(sum(scores.values()), 1)
        return scores

    def _score_dragon_leader(
        self,
        evt: LimitEvent,
        snapshot: MarketSnapshot | None,
        sector_strength: float,
        weights: dict,
    ) -> dict:
        """龙头观察评分。"""
        scores = {
            "market": self._score_market(snapshot) * weights.get("market", 0.05),
            "sector": sector_strength * 100 * weights.get("sector", 0.30),
            "position": 75.0 * weights.get("position", 0.30),
            "volume_price": 65.0 * weights.get("volume_price", 0.20),
            "catalyst": 45.0 * weights.get("catalyst", 0.10),
            "surprise": 30.0 * weights.get("surprise", 0.05),
        }
        scores["total"] = round(sum(scores.values()), 1)
        return scores

    def _score_market(self, snapshot: MarketSnapshot | None) -> float:
        """市场环境评分。"""
        if snapshot is None:
            return 50.0
        good_emotions = {MarketEmotion.ADVANCE, MarketEmotion.REPAIR}
        if snapshot.emotion in good_emotions:
            return 80.0
        if snapshot.emotion == MarketEmotion.ICE:
            return 20.0
        if snapshot.emotion == MarketEmotion.RETREAT:
            return 15.0
        if snapshot.emotion == MarketEmotion.CLIMAX:
            return 60.0
        return 50.0

    def _score_sector(self, evt: LimitEvent) -> float:
        """板块强度评分。"""
        if evt.sector_code is None:
            return 30.0
        sector_snap = self.session.scalar(
            select(SectorSnapshot)
            .where(
                SectorSnapshot.sector_code == evt.sector_code,
                SectorSnapshot.trade_date == evt.trade_date,
            )
        )
        if sector_snap is None:
            return 30.0
        return min(100.0, sector_snap.strength_score)

    def _eval_sector_position(self, evt: LimitEvent, trade_date: date) -> float:
        """评估板块地位 (0-1)。"""
        if evt.sector_code is None:
            return 0.3
        # 板块内涨停数
        same_sector_boards = self.session.scalar(
            select(LimitEvent.board_count)
            .where(
                LimitEvent.sector_code == evt.sector_code,
                LimitEvent.trade_date == trade_date,
            )
            .order_by(LimitEvent.board_count.desc())
            .limit(1)
        )
        if same_sector_boards is None:
            return 0.3
        if evt.board_count >= same_sector_boards:
            return 0.8
        if evt.board_count >= same_sector_boards - 1:
            return 0.5
        return 0.2

    def _eval_identification(self, evt: LimitEvent, trade_date: date) -> float:
        """评估辨识度 (0-1)。"""
        board_factor = min(1.0, evt.board_count / 5.0)
        sector_factor = self._eval_sector_position(evt, trade_date)
        return board_factor * 0.6 + sector_factor * 0.4
