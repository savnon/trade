"""M4: 消息与 AI 研究服务。

- NewsIngestService: 公告/新闻采集与去重
- AIResearchService: 固定结构 AI 研究输出（含降级）
- EventClassifier: 事件分类
- EntityExtractor: 金融实体抽取
- DedupService: 转载去重
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    AIAnalysis,
    Candidate,
    Evidence,
    NewsEvent,
    NewsEventType,
    SourceLevel,
)
from trade_workbench.repositories.analysis import (
    AIAnalysisRepository,
    EvidenceRepository,
    NewsEventRepository,
)
from trade_workbench.services.ai_model_config import (
    OpenAICompatibleClient,
    get_enabled_ai_model_config,
)

_UTC = UTC


class EventClassifier:
    """规则式事件分类器。"""

    KEYWORDS: dict[NewsEventType, list[str]] = {
        NewsEventType.POLICY: ["政策", "规划", "意见", "通知", "办法", "条例", "补贴", "减税"],
        NewsEventType.ORDER: ["订单", "中标", "合同", "协议", "采购", "供货"],
        NewsEventType.EARNINGS: ["业绩", "净利", "营收", "年报", "季报", "预增", "预减", "扭亏"],
        NewsEventType.MA: ["并购", "重组", "收购", "合并", "分立", "借壳"],
        NewsEventType.BUYBACK: ["回购", "增持", "员工持股"],
        NewsEventType.REDUCTION: ["减持", "清仓", "协议转让"],
        NewsEventType.REGULATION: ["监管", "处罚", "问询", "警示", "立案", "ST", "退市"],
        NewsEventType.CLARIFICATION: ["澄清", "说明", "更正", "补正"],
    }

    @classmethod
    def classify(cls, title: str, summary: str = "") -> NewsEventType:
        text = f"{title} {summary}"
        for evt_type, keywords in cls.KEYWORDS.items():
            if any(kw in text for kw in keywords):
                return evt_type
        return NewsEventType.OTHER


class EntityExtractor:
    """简易金融实体抽取 — 基于正则。"""

    # 6位数字（股票代码）
    CODE_PATTERN = re.compile(r"\b(6\d{5}|0\d{5}|3\d{5})\b")
    # 金额
    AMOUNT_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*(亿|万|百万|千万|元)")
    # 日期
    DATE_PATTERN = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日")

    @classmethod
    def extract(cls, text: str) -> dict:
        codes = list(set(cls.CODE_PATTERN.findall(text)))
        amounts = [
            {"value": m[0], "unit": m[1]}
            for m in cls.AMOUNT_PATTERN.finditer(text)
        ]
        dates = [
            f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}"
            for m in cls.DATE_PATTERN.finditer(text)
        ]
        return {
            "security_codes": codes,
            "amounts": amounts,
            "dates": dates,
        }

    @classmethod
    def extract_related_codes(cls, text: str) -> list[str]:
        return list(set(cls.CODE_PATTERN.findall(text)))


class DedupService:
    """转载去重 — 基于标题相似度 + URL hash。"""

    @staticmethod
    def title_hash(title: str) -> str:
        normalized = DedupService._normalize_title(title)
        return hashlib.md5(normalized.encode()).hexdigest()

    @staticmethod
    def _normalize_title(title: str) -> str:
        return re.sub(r"[^\w\u4e00-\u9fff]", "", title.lower())

    @staticmethod
    def is_duplicate(
        title: str,
        url: str,
        existing: list[NewsEvent],
        threshold: float = 0.8,
    ) -> NewsEvent | None:
        url_hash = hashlib.md5(url.encode()).hexdigest()
        for evt in existing:
            if hashlib.md5(evt.url.encode()).hexdigest() == url_hash:
                return evt
            # Title similarity: Jaccard on character bigrams
            sim = DedupService._title_similarity(title, evt.title)
            if sim >= threshold:
                return evt
        return None

    @staticmethod
    def _title_similarity(a: str, b: str) -> float:
        a = DedupService._normalize_title(a)
        b = DedupService._normalize_title(b)
        if not a or not b:
            return 0.0
        if min(len(a), len(b)) >= 8 and (a in b or b in a):
            return 1.0
        bigrams_a = {a[i : i + 2] for i in range(len(a) - 1)}
        bigrams_b = {b[i : i + 2] for i in range(len(b) - 1)}
        if not bigrams_a or not bigrams_b:
            return 0.0
        intersection = bigrams_a & bigrams_b
        union = bigrams_a | bigrams_b
        return len(intersection) / len(union)


class NewsIngestService:
    """消息采集编排 — 采集 → 分类 → 实体抽取 → 去重。"""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = NewsEventRepository(session)

    def ingest_one(
        self,
        title: str,
        url: str,
        published_at: datetime,
        source_name: str,
        source_level: SourceLevel = SourceLevel.AGGREGATOR,
        summary: str = "",
    ) -> NewsEvent:
        """采集单条新闻：去重 → 分类 → 实体抽取 → 持久化。"""
        # Check URL uniqueness
        existing = self.repo.find_by_url(url)
        if existing:
            return existing

        # Check for duplicates
        similar = self.repo.find_similar(title)
        is_dup = False
        duplicate_of_id = None
        for s in similar:
            if DedupService._title_similarity(title, s.title) >= 0.8:
                is_dup = True
                duplicate_of_id = s.id
                break

        # Classify
        event_type = EventClassifier.classify(title, summary)

        # Extract entities
        entities = EntityExtractor.extract(f"{title} {summary}")
        related_codes = entities.pop("security_codes", [])

        event = NewsEvent(
            title=title,
            url=url,
            published_at=published_at,
            scraped_at=datetime.now(_UTC),
            source_name=source_name,
            source_level=source_level,
            event_type=event_type,
            summary=summary,
            related_codes_json=json.dumps(related_codes),
            is_duplicate=is_dup,
            duplicate_of_id=duplicate_of_id,
            entities_json=json.dumps(entities, ensure_ascii=False),
            created_at=datetime.now(_UTC),
        )
        self.repo.add(event)
        self.session.commit()
        return event

    def list_events(
        self,
        code: str | None = None,
        event_type: str | None = None,
        limit: int = 50,
    ) -> list[NewsEvent]:
        return self.repo.list(code=code, event_type=event_type, limit=limit)


class AIModelClient(Protocol):
    """AI 模型客户端协议 — 可替换为真实实现。"""

    def analyze(self, prompt: str) -> str:
        """发送 prompt，返回模型输出文本。"""
        ...


class RuleBasedAIModelClient:
    """模拟 AI 模型 — 当真实模型不可用时使用。"""

    def analyze(self, prompt: str) -> str:
        return json.dumps(
            {
                "support_reasons": "基于涨停事件和板块强度，短期资金关注度高。",
                "counter_risks": "高位分歧风险，炸板率偏高，需关注次日竞价。",
                "unknowns": "无法确定主力资金意图和次日开盘方向。",
                "confidence": 0.5,
            },
            ensure_ascii=False,
        )


class AIResearchService:
    """AI 研究服务 — 固定结构输出，含降级。"""

    MODEL_VERSION = "local-rule-v1.0"
    PROMPT_VERSION = "v1.0"

    def __init__(self, session: Session, client: AIModelClient | None = None) -> None:
        self.session = session
        self.client = client or self._build_configured_client()
        self.repo = AIAnalysisRepository(session)
        self.evidence_repo = EvidenceRepository(session)

    def _build_configured_client(self) -> AIModelClient:
        config = get_enabled_ai_model_config(self.session)
        if not config:
            return RuleBasedAIModelClient()
        return OpenAICompatibleClient.from_config(config)

    def analyze_candidate(
        self,
        candidate: Candidate,
        evidence_list: list[Evidence] | None = None,
    ) -> AIAnalysis:
        """为候选生成 AI 研究输出。

        降级策略：
        1. 尝试调用 AI 模型
        2. 如果失败/超时，使用规则模板生成降级输出
        3. 无论如何都返回 AIAnalysis 记录，is_available 标记是否使用了真实 AI
        """
        if evidence_list is None:
            evidence_list = self.evidence_repo.list_by_candidate(candidate.id)

        evidence_ids = [e.id for e in evidence_list]
        evidence_text = "\n".join(f"- [{e.stance}] {e.fact}" for e in evidence_list)

        prompt = self._build_prompt(candidate, evidence_text)
        is_available = True
        fallback_reason = None
        support_reasons = ""
        counter_risks = ""
        unknowns = ""
        confidence = 0.0

        try:
            raw_output = self.client.analyze(prompt)
            raw_output = self._strip_json_fence(raw_output)
            parsed = json.loads(raw_output)
            support_reasons = parsed.get("support_reasons", "")
            counter_risks = parsed.get("counter_risks", "")
            unknowns = parsed.get("unknowns", "")
            confidence = float(parsed.get("confidence", 0.0))
        except Exception as e:
            is_available = False
            fallback_reason = f"AI 模型不可用: {e}"
            support_reasons, counter_risks, unknowns, confidence = self._fallback_output(
                candidate, evidence_list
            )

        analysis = AIAnalysis(
            candidate_id=candidate.id,
            model_version=self._model_version() if is_available else "fallback-rules",
            prompt_version=self.PROMPT_VERSION,
            evidence_ids_json=json.dumps(evidence_ids),
            support_reasons=support_reasons,
            counter_risks=counter_risks,
            unknowns=unknowns,
            confidence=confidence,
            is_available=is_available,
            fallback_reason=fallback_reason,
            created_at=datetime.now(_UTC),
        )
        self.repo.add(analysis)
        self.session.commit()
        return analysis

    def _build_prompt(self, candidate: Candidate, evidence_text: str) -> str:
        return (
            f"候选: {candidate.security_name}({candidate.security_code})\n"
            f"策略: {candidate.strategy_type}\n"
            f"入选理由: {candidate.inclusion_reason}\n"
            f"证据:\n{evidence_text}\n\n"
            f"请输出: 支持理由、反方风险、未知项、置信度"
        )

    def _model_version(self) -> str:
        if isinstance(self.client, OpenAICompatibleClient):
            return f"{self.client.provider}:{self.client.model}"
        return self.MODEL_VERSION

    @staticmethod
    def _strip_json_fence(value: str) -> str:
        text = value.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        return text.strip()

    @staticmethod
    def _fallback_output(
        candidate: Candidate, evidence_list: list[Evidence]
    ) -> tuple[str, str, str, float]:
        """规则式降级输出 — AI 不可用时使用。"""
        support = [e.fact for e in evidence_list if e.stance == "support"]
        counter = [e.fact for e in evidence_list if e.stance == "counter"]

        support_text = "; ".join(support) if support else candidate.inclusion_reason
        counter_text = "; ".join(counter) if counter else "暂无明确反方风险"
        unknowns = "AI 模型不可用，以上为规则降级输出，建议人工复核。"
        confidence = 0.3

        return support_text, counter_text, unknowns, confidence
