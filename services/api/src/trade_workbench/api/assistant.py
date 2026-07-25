from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from trade_workbench.db.session import get_session
from trade_workbench.domain.schemas import AssistantChatRequest, AssistantChatResponse
from trade_workbench.providers.akshare import AkShareProvider
from trade_workbench.services.ai_model_config import (
    OpenAICompatibleClient,
    get_enabled_ai_model_config,
)

router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"])
SessionDependency = Annotated[Session, Depends(get_session)]


@router.post("/chat", response_model=AssistantChatResponse)
def chat_with_assistant(
    payload: AssistantChatRequest,
    session: SessionDependency,
) -> AssistantChatResponse:
    question = payload.message.strip()
    ak_context, data_sources = _akshare_context(question)
    if not question:
        return AssistantChatResponse(
            answer="你可以直接输入要分析的问题，例如：今天市场强不强？哪个板块最值得复盘？这个候选股的主要风险是什么？",
            model="local-rules",
            used_ai=False,
            data_sources=data_sources,
        )

    config = get_enabled_ai_model_config(session)
    if not config:
        return AssistantChatResponse(
            answer=_local_answer(question, payload.page, payload.path, ak_context),
            model="local-rules",
            used_ai=False,
            fallback_reason="AI 模型未启用或 API Key 未配置。",
            data_sources=data_sources or ["local-rules"],
        )

    client = OpenAICompatibleClient.from_config(config)
    messages = [
        {
            "role": "system",
            "content": (
                "你是 Trade 工作台里的 A 股短线研究助手。"
                "回答要简洁、直接、可执行，必须说明数据依据和不确定性。"
                "不要承诺收益，不要替用户下单。"
            ),
        },
        {
            "role": "user",
            "content": (
                f"当前页面: {payload.page or '未知'}\n"
                f"当前路径: {payload.path or '未知'}\n"
                f"AKShare实时查询结果:\n{ak_context or '本次没有触发 AKShare 查询。'}\n"
                "请结合当前页面上下文回答用户问题。"
            ),
        },
    ]
    for item in payload.history[-8:]:
        if item.role in {"user", "assistant"} and item.content.strip():
            messages.append({"role": item.role, "content": item.content.strip()[:1200]})
    messages.append({"role": "user", "content": question})

    try:
        answer = client.chat(messages)
        return AssistantChatResponse(
            answer=answer,
            model=f"{client.provider}:{client.model}",
            used_ai=True,
            data_sources=data_sources,
        )
    except Exception as exc:
        return AssistantChatResponse(
            answer=_local_answer(question, payload.page, payload.path, ak_context),
            model="local-rules",
            used_ai=False,
            fallback_reason=f"AI 调用失败：{str(exc)[:240]}",
            data_sources=data_sources or ["local-rules"],
        )


def _local_answer(question: str, page: str, path: str, ak_context: str = "") -> str:
    page_name = page or path or "当前页面"
    hints = [
        f"我现在能识别你在「{page_name}」，但真实大模型还没有启用。",
        "要开始完整对话：进入「AI配置」，填写 Base URL、模型名和 API Key，测试通过后启用。",
        "启用后你可以问：市场宽度说明了什么、涨停天梯怎么看、"
        "某只股票的 K 线风险、训练交易哪里做错了。",
    ]
    if any(keyword in question for keyword in ["复盘", "市场", "宽度", "涨停", "板块"]):
        hints.append("当前本地规则建议：先确认数据下载是否完整，再看涨跌家数、连板高度、板块强度和炸板率是否互相验证。")
    elif any(keyword in question for keyword in ["训练", "买", "卖", "交易"]):
        hints.append("当前本地规则建议：训练里先固定买卖规则，记录买入理由、失效条件和卖出依据，再看回放后的执行偏差。")
    else:
        hints.append(
            "当前本地规则建议：把问题限定到一个页面、一个日期或一只股票，AI 的分析会更有用。"
        )
    if ak_context:
        hints.append(f"AKShare 查询结果：\n{ak_context}")
    return "\n".join(f"- {item}" for item in hints)


def _akshare_context(question: str) -> tuple[str, list[str]]:
    should_query = any(
        keyword in question
        for keyword in [
            "akshare",
            "AKShare",
            "网上",
            "网络",
            "搜索",
            "查询",
            "行情",
            "K线",
            "k线",
            "涨停",
            "连板",
            "天梯",
            "股票",
        ]
    )
    codes = sorted(set(re.findall(r"\b(?:6|0|3)\d{5}\b", question)))
    if not should_query and not codes:
        return "", []

    provider = AkShareProvider()
    trade_date = _extract_date(question)
    sections: list[str] = []
    sources = ["akshare"]

    try:
        if codes:
            for code in codes[:3]:
                start = trade_date - timedelta(days=90)
                result = provider.fetch_bars(code, start, trade_date, period="daily")
                if result.errors:
                    sections.append(f"{code} 日K查询失败：{'; '.join(result.errors[:2])}")
                    continue
                bars = result.data[-8:]
                if not bars:
                    sections.append(f"{code} 最近 90 天没有返回日K数据。")
                    continue
                latest = bars[-1]
                previous = bars[-2] if len(bars) >= 2 else None
                change = (
                    ((latest.close - previous.close) / previous.close) * 100
                    if previous and previous.close
                    else None
                )
                sections.append(
                    f"{code} 最新日K：{latest.observed_at.date()} "
                    f"开{latest.open} 高{latest.high} 低{latest.low} 收{latest.close} "
                    f"成交额{latest.amount}"
                    + (f" 涨跌幅{change:.2f}%" if change is not None else "")
                )

        if any(keyword in question for keyword in ["涨停", "连板", "天梯"]):
            pool = provider.fetch_limit_up_pool(trade_date)
            top = sorted(pool, key=lambda item: item.get("board_count", 0), reverse=True)[:20]
            if top:
                rows = [
                    f"{item['name']}({item['code']}) {item['board_count']}板 "
                    f"{item.get('sector') or '-'}"
                    for item in top
                ]
                sections.append(f"{trade_date} AKShare涨停池前20： " + "；".join(rows))
            else:
                sections.append(f"{trade_date} AKShare涨停池无返回数据。")

        if not codes and any(keyword in question for keyword in ["搜索", "查股票", "股票"]):
            keyword = _extract_stock_keyword(question)
            if keyword:
                securities = provider.fetch_securities()
                matches = [
                    item
                    for item in securities.data
                    if (
                        keyword in item.name
                        or keyword in item.code
                        or keyword in (item.sector or "")
                    )
                ][:12]
                if matches:
                    sections.append(
                        "股票搜索："
                        + "；".join(
                            f"{item.name}({item.code}) {item.sector or '-'}" for item in matches
                        )
                    )
                elif securities.errors:
                    sections.append(f"股票搜索失败：{'; '.join(securities.errors[:2])}")
                else:
                    sections.append(f"没有在 AKShare 证券列表里找到「{keyword}」。")
    except Exception as exc:
        sections.append(f"AKShare 查询异常：{str(exc)[:240]}")

    return "\n".join(sections), sources if sections else []


def _extract_date(text: str) -> date:
    match = re.search(r"(20\d{2})[-/]?(\d{2})[-/]?(\d{2})", text)
    if match:
        try:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            pass
    return datetime.now(ZoneInfo("Asia/Shanghai")).date()


def _extract_stock_keyword(text: str) -> str:
    cleaned = re.sub(r"\b(?:6|0|3)\d{5}\b", " ", text)
    for token in re.findall(r"[\u4e00-\u9fffA-Za-z0-9]{2,}", cleaned):
        if token.lower() in {"akshare", "k线"}:
            continue
        if token in {"搜索", "查询", "股票", "行情", "帮我", "一下"}:
            continue
        return token
    return ""
