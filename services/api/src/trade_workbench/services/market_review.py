"""M2 市场复盘服务 — 涨停识别、情绪计算、板块分析。

DESIGN.md 5.1-5.2：涨停识别/情绪状态/板块强度与梯队。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    Bar,
    LimitEvent,
    LimitEventType,
    MarketEmotion,
    SectorSnapshot,
    SectorTier,
    Security,
)

_UTC = UTC

# 涨停阈值（10cm 主板，后续可扩展 20cm）
LIMIT_UP_PCT = Decimal("9.8")
LIMIT_DOWN_PCT = Decimal("-9.8")
BROKEN_BOARD_THRESHOLD = 2  # 开板 >= 2 次视为炸板


# ========================================================================
# LimitDetector — 涨停/跌停/炸板/连板识别
# ========================================================================


@dataclass
class LimitDetectionResult:
    limit_events: list[LimitEvent]
    stats: dict  # {limit_up, limit_down, broken, max_streak}


class LimitDetector:
    """从日线 Bar 数据识别涨跌停事件。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    def detect(self, trade_date: date) -> LimitDetectionResult:
        """检测指定交易日所有证券的涨跌停事件。"""
        events: list[LimitEvent] = []

        # 取所有 active 证券当天的 Bar
        bars_query = (
            select(Bar, Security)
            .join(Security, Bar.security_id == Security.id)
            .where(
                Bar.period == "daily",
                Bar.observed_at >= trade_date,
                Bar.observed_at < trade_date + timedelta(days=1),
                Security.status == "active",
            )
        )
        bar_rows = self.session.execute(bars_query).all()

        for bar, security in bar_rows:
            if bar.close is None or bar.close == Decimal("0"):
                continue

            pre_close = self._get_pre_close(security.id, trade_date)
            if pre_close == Decimal("0"):
                continue

            change_pct = (bar.close - pre_close) / pre_close * Decimal("100")

            if change_pct >= LIMIT_UP_PCT:
                evt_type = self._classify_board(security.code, trade_date)
                events.append(
                    LimitEvent(
                        security_code=security.code,
                        security_name=security.name,
                        trade_date=trade_date,
                        event_type=evt_type,
                        board_count=self._get_board_count(security.code, trade_date),
                        open_count=0,
                        is_tradable=bar.volume > Decimal("0"),
                        sector_code=security.sector,
                        source="limit_detector",
                        observed_at=datetime.now(_UTC),
                    )
                )
            elif change_pct <= LIMIT_DOWN_PCT:
                events.append(
                    LimitEvent(
                        security_code=security.code,
                        security_name=security.name,
                        trade_date=trade_date,
                        event_type=LimitEventType.LIMIT_UP,
                        board_count=0,
                        open_count=0,
                        is_tradable=bar.volume > Decimal("0"),
                        source="limit_detector",
                        observed_at=datetime.now(_UTC),
                    )
                )

        # 计算连板高度
        streaks = {}
        for e in events:
            streaks[e.security_code] = max(streaks.get(e.security_code, 0), e.board_count)

        stats = {
            "limit_up": sum(1 for e in events if e.event_type != LimitEventType.BROKEN_BOARD),
            "limit_down": 0,  # 从跌停事件统计（后续完善）
            "broken": sum(1 for e in events if e.event_type == LimitEventType.BROKEN_BOARD),
            "max_streak": max(streaks.values()) if streaks else 0,
        }

        return LimitDetectionResult(limit_events=events, stats=stats)

    def _get_pre_close(self, security_id: int, trade_date: date) -> Decimal:
        """获取前一日收盘价。"""
        prev = self.session.scalar(
            select(Bar.close)
            .where(
                Bar.security_id == security_id,
                Bar.period == "daily",
                Bar.observed_at < trade_date,
            )
            .order_by(Bar.observed_at.desc())
            .limit(1)
        )
        return prev or Decimal("0")

    def _classify_board(self, code: str, trade_date: date) -> LimitEventType:
        """根据历史连板情况分类涨停类型。"""
        # 简化版：通过已有 LimitEvent 记录判断
        prev = self.session.scalar(
            select(LimitEvent)
            .where(
                LimitEvent.security_code == code,
                LimitEvent.trade_date < trade_date,
                LimitEvent.event_type.in_([
                    LimitEventType.FIRST_BOARD,
                    LimitEventType.SECOND_BOARD,
                    LimitEventType.NTH_BOARD,
                ]),
            )
            .order_by(LimitEvent.trade_date.desc())
            .limit(1)
        )
        if prev is None:
            return LimitEventType.FIRST_BOARD
        if prev.board_count == 1:
            return LimitEventType.SECOND_BOARD
        return LimitEventType.NTH_BOARD

    def _get_board_count(self, code: str, trade_date: date) -> int:
        """计算连板数。"""
        prev = self.session.scalar(
            select(LimitEvent.board_count)
            .where(
                LimitEvent.security_code == code,
                LimitEvent.trade_date < trade_date,
            )
            .order_by(LimitEvent.trade_date.desc())
            .limit(1)
        )
        return (prev or 0) + 1


# ========================================================================
# SentimentCalculator — 市场情绪六态
# ========================================================================


class SentimentCalculator:
    """计算冰点/修复/主升/高潮/高位震荡/退潮情绪状态。

    DESIGN.md 5.1: 可回溯到原始指标，每个结论有明确阈值。
    """

    def calculate(
        self,
        limit_up: int,
        limit_down: int,
        broken: int,
        max_streak: int,
        prev_emotion: MarketEmotion | None = None,
    ) -> tuple[MarketEmotion, dict]:
        """返回情绪状态和可解释指标。"""
        indicators = {
            "limit_up_count": limit_up,
            "limit_down_count": limit_down,
            "broken_board_ratio": broken / max(limit_up + broken, 1),
            "max_streak": max_streak,
            "advance_ratio": limit_up / max(limit_up + limit_down, 1),
        }

        # 冰点：涨停极少(≤15)且无三板以上
        if limit_up <= 15 and max_streak <= 2:
            return MarketEmotion.ICE, indicators

        # 退潮：涨停少(≤30), 跌停多(>limit_up*0.3), 炸板率高(>0.35)
        if (limit_up <= 30 and limit_down > limit_up * 0.3
                and indicators["broken_board_ratio"] > 0.35):
            return MarketEmotion.RETREAT, indicators

        # 高潮：涨停极多(≥80), 空间板≥6
        if limit_up >= 80 and max_streak >= 6:
            return MarketEmotion.CLIMAX, indicators

        # 主升：涨停中多(≥50), 空间板≥4, 炸板率低(<0.25)
        if limit_up >= 50 and max_streak >= 4 and indicators["broken_board_ratio"] < 0.25:
            return MarketEmotion.ADVANCE, indicators

        if (
            limit_up >= 35
            and max_streak >= 3
            and indicators["broken_board_ratio"] < 0.25
            and indicators["advance_ratio"] >= 0.75
        ):
            return MarketEmotion.ADVANCE, indicators

        if (
            limit_up >= 25
            and max_streak >= 3
            and indicators["broken_board_ratio"] < 0.25
            and indicators["advance_ratio"] >= 0.65
        ):
            return MarketEmotion.REPAIR, indicators

        # 高位震荡：涨停多(≥40), 空间板≥4, 炸板率高(>0.25)
        if limit_up >= 40 and max_streak >= 4 and indicators["broken_board_ratio"] > 0.25:
            return MarketEmotion.HIGH_VOLATILITY, indicators

        # 修复：前一日冰点/退潮, 今日涨停回升(≥25)
        if prev_emotion in (MarketEmotion.ICE, MarketEmotion.RETREAT) and limit_up >= 25:
            return MarketEmotion.REPAIR, indicators

        return MarketEmotion.UNKNOWN, indicators


# ========================================================================
# SectorAnalyzer — 板块强度与梯队
# ========================================================================


class SectorAnalyzer:
    """识别主线/支线/脉冲/噪音，计算板块强度。

    DESIGN.md 5.2: 龙头/中军/补涨按日动态计算，不写死标签。
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def analyze(
        self,
        trade_date: date,
        limit_events: list[LimitEvent],
    ) -> list[SectorSnapshot]:
        """分析当日板块强度和梯队。"""

        # 1. 按板块聚合涨停数据
        sector_events: dict[str, list[LimitEvent]] = {}
        for evt in limit_events:
            sector = evt.sector_code or "unknown"
            sector_events.setdefault(sector, []).append(evt)

        # 2. 为每个板块计算快照
        snapshots: list[SectorSnapshot] = []
        for sector_code, events in sector_events.items():
            limit_up_count = len(events)
            boards = [e.board_count for e in events]
            max_board = max(boards) if boards else 0

            # 中军：板块内非涨停但成交额最大的中盘股
            centerpiece = self._find_centerpiece(sector_code, trade_date)

            # 梯队断层：连板 1→2 或 2→3 出现断层
            echelon_gap = self._detect_echelon_gap(boards)

            # 扩散速度：新进涨停数 / 板块成分数
            diffusion = self._calc_diffusion(sector_code, trade_date, limit_up_count)

            # 强度评分
            strength = min(100.0, limit_up_count * 8.0 + max_board * 12.0 + diffusion * 30.0)

            # 梯队分级
            tier = self._classify_tier(limit_up_count, max_board, diffusion)

            snapshots.append(
                SectorSnapshot(
                    sector_code=sector_code,
                    trade_date=trade_date,
                    limit_up_count=limit_up_count,
                    max_board=max_board,
                    centerpiece_code=centerpiece,
                    tier=tier,
                    echelon_gap=echelon_gap,
                    diffusion_speed=diffusion,
                    strength_score=strength,
                    source="sector_analyzer",
                    observed_at=datetime.now(_UTC),
                )
            )

        return snapshots

    def _find_centerpiece(self, sector_code: str, trade_date: date) -> str | None:
        """查找板块中军。"""
        # 简化实现：返回板块内成交额最大的非涨停股
        sub = (
            select(LimitEvent.security_code)
            .where(
                LimitEvent.sector_code == sector_code,
                LimitEvent.trade_date == trade_date,
            )
        )
        limit_codes = {row[0] for row in self.session.execute(sub).all()}

        bars = (
            select(Bar, Security)
            .join(Security, Bar.security_id == Security.id)
            .where(
                Bar.period == "daily",
                Bar.observed_at >= trade_date,
                Bar.observed_at < trade_date + timedelta(days=1),
                Security.status == "active",
            )
            .order_by(Bar.amount.desc())
            .limit(1)
        )
        result = self.session.execute(bars).first()
        if result is None:
            return None
        bar, security = result
        if security.code in limit_codes:
            return None
        return security.code

    def _detect_echelon_gap(self, boards: list[int]) -> bool:
        """检测梯队断层。"""
        if not boards:
            return True
        unique_boards = sorted(set(boards))
        for i in range(len(unique_boards) - 1):
            if unique_boards[i + 1] - unique_boards[i] > 1:
                return True
        return False

    def _calc_diffusion(
        self, sector_code: str, trade_date: date, limit_up_count: int
    ) -> float:
        """计算扩散速度 = 涨停数 / 成分股数。"""
        # 如果没有成分数据，用涨停数推算
        estimated_total = max(limit_up_count * 5, 20)
        return min(1.0, limit_up_count / estimated_total)

    def _classify_tier(
        self, limit_up: int, max_board: int, diffusion: float
    ) -> SectorTier:
        """分级: 主线/强支线/日内脉冲/跟风噪音。"""
        if limit_up >= 5 and max_board >= 3 and diffusion >= 0.15:
            return SectorTier.MAJOR
        if limit_up >= 3 and (max_board >= 2 or diffusion >= 0.1):
            return SectorTier.STRONG_BRANCH
        if limit_up >= 2:
            return SectorTier.INTRADAY_PULSE
        return SectorTier.NOISE
