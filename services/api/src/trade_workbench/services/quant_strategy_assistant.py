from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from trade_workbench.domain.schemas import (
    QuantStrategyAssistantCapabilities,
    QuantStrategyAssistantCapability,
    QuantStrategyAssistantRequest,
    QuantStrategyAssistantResponse,
    QuantStrategyAssistantRule,
    QuantStrategyConfig,
)
from trade_workbench.services.ai_model_config import (
    OpenAICompatibleClient,
    get_enabled_ai_model_config,
)
from trade_workbench.services.quant_backtest import BUILTIN_FACTORS


@dataclass(frozen=True)
class FactorIntent:
    code: str
    weight: float
    keywords: tuple[str, ...]
    label: str


FACTOR_INTENTS = [
    FactorIntent("momentum_5d", 0.18, ("短线强势", "强势", "5日涨幅", "五日涨幅"), "短线动量"),
    FactorIntent("momentum_20d", 0.14, ("趋势", "20日涨幅", "二十日涨幅", "中期强势"), "阶段动量"),
    FactorIntent("ma5_bias", 0.1, ("站上5日", "5日线", "五日线", "均线"), "MA5乖离"),
    FactorIntent("ma20_slope", 0.1, ("20日线向上", "二十日线向上", "均线向上", "斜率"), "MA20斜率"),
    FactorIntent("volume_ratio_5", 0.12, ("放量", "量比", "成交量放大"), "放量强度"),
    FactorIntent("liquidity_shock", 0.08, ("资金", "成交额放大", "流动性冲击"), "流动性冲击"),
    FactorIntent("amount_rank", 0.1, ("成交额", "流动性", "大成交"), "成交额分位"),
    FactorIntent("sector_strength", 0.12, ("板块强", "热点", "主线", "题材"), "板块强度"),
    FactorIntent("low_volatility_20d", 0.08, ("低波动", "稳健", "回撤小"), "低波动"),
    FactorIntent("atr_14", 0.06, ("atr", "波动小", "振幅小"), "ATR风险"),
    FactorIntent("reversal_1d", 0.08, ("超跌", "反转", "回踩"), "短线反转"),
    FactorIntent("intraday_strength", 0.04, ("收盘强", "尾盘强", "承接"), "日内强度"),
    FactorIntent("price_volume_corr_10d", 0.04, ("量价配合", "价量齐升", "量价"), "价量相关"),
]


def assistant_capabilities() -> QuantStrategyAssistantCapabilities:
    return QuantStrategyAssistantCapabilities(
        examples=[
            "选最近5日强势、板块也强、成交额大于5000万的股票，最多5只，单票20%，持有5天，止损8%，止盈20%。",
            "做低波动趋势策略：20日趋势向上，ATR低，成交额大于1亿，排除ST，最多3只。",
            "找超跌反转：昨天跌幅较大但尾盘承接强，低价股排除，持有3天，止损5%。",
        ],
        capabilities=[
            QuantStrategyAssistantCapability(
                title="自然语言条件",
                items=["支持中文短句描述选股、仓位、止盈止损、持有期、成交额和股价范围。"],
            ),
            QuantStrategyAssistantCapability(
                title="Python 风格预览",
                items=["生成 initialize、before_trading、handle_data、risk_control 等结构化代码。"],
            ),
            QuantStrategyAssistantCapability(
                title="受控执行",
                items=[
                    "不直接执行任意 Python，编译为安全的 QuantStrategyConfig 后走统一回测引擎。"
                ],
            ),
            QuantStrategyAssistantCapability(
                title="保存与回测",
                items=["生成后可一键保存为策略，也可以直接选择区间运行回测。"],
            ),
        ],
        supported_factors=[str(item["code"]) for item in BUILTIN_FACTORS],
    )


def compile_strategy(
    request: QuantStrategyAssistantRequest,
    session: Session | None = None,
) -> QuantStrategyAssistantResponse:
    prompt = request.prompt.strip()
    base = request.base_config.model_copy(deep=True)
    rules: list[QuantStrategyAssistantRule] = []
    warnings: list[str] = []
    diagnostics: list[str] = []
    if not prompt:
        warnings.append("请输入策略条件，当前返回默认多因子策略。")

    factors = _compile_factors(prompt, rules)
    if factors:
        base.factors = _normalize_weights(factors)
    else:
        diagnostics.append("未识别到明确因子条件，保留当前页面因子权重。")

    _compile_numeric_rules(prompt, base, rules)
    _compile_boolean_rules(prompt, base, rules)
    ai_used = False
    if request.use_ai and session is not None:
        ai_used = _apply_ai_overrides(prompt, base, rules, diagnostics, session)
    _validate_config(base, diagnostics, warnings)
    name = request.strategy_name.strip() or _strategy_name(prompt, base)
    description = _description(prompt, rules)
    return QuantStrategyAssistantResponse(
        name=name,
        description=description,
        config=base,
        python_code=_python_code(name, description, base, rules),
        rules=rules,
        diagnostics=diagnostics,
        warnings=warnings,
        ai_used=ai_used,
    )


def _apply_ai_overrides(
    prompt: str,
    config: QuantStrategyConfig,
    rules: list[QuantStrategyAssistantRule],
    diagnostics: list[str],
    session: Session | None = None,
) -> bool:
    if session is None:
        return False
    model_config = get_enabled_ai_model_config(session)
    if model_config is None:
        diagnostics.append("未启用 AI 模型，已使用本地规则编译器。")
        return False
    client = OpenAICompatibleClient.from_config(model_config)
    factor_codes = ", ".join(str(item["code"]) for item in BUILTIN_FACTORS)
    instruction = f"""
你是A股量化策略编译器。把用户条件转换成JSON，不要输出解释。
只允许使用这些因子：{factor_codes}
JSON字段：
name:string
factors: object<string, number>
top_n:int
max_positions:int
max_position_pct:number
min_amount:number
min_price:number
max_price:number
holding_days:int
rebalance_interval:int
stop_loss_pct:number
take_profit_pct:number
exclude_st:boolean
rules: array<object kind,label,value>
用户条件：{prompt}
"""
    try:
        payload = _extract_json(client.analyze(instruction))
    except Exception as exc:
        diagnostics.append(f"AI 编译失败，已回退本地规则：{str(exc)[:120]}")
        return False
    _apply_ai_payload(payload, config, rules)
    diagnostics.append("AI 已参与策略条件解析，后端已完成安全参数校验。")
    return True


def _extract_json(content: str) -> dict[str, object]:
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).strip()
        text = re.sub(r"```$", "", text).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        text = text[start : end + 1]
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("AI response is not a JSON object")
    return data


def _apply_ai_payload(
    payload: dict[str, object],
    config: QuantStrategyConfig,
    rules: list[QuantStrategyAssistantRule],
) -> None:
    allowed = {str(item["code"]) for item in BUILTIN_FACTORS}
    raw_factors = payload.get("factors")
    if isinstance(raw_factors, dict):
        factors = {
            str(code): float(value)
            for code, value in raw_factors.items()
            if str(code) in allowed and isinstance(value, int | float)
        }
        if factors:
            config.factors = _normalize_weights(factors)
    for field, minimum, maximum in [
        ("top_n", 1, 50),
        ("max_positions", 1, 50),
        ("holding_days", 1, 120),
        ("rebalance_interval", 1, 60),
    ]:
        value = payload.get(field)
        if isinstance(value, int | float):
            setattr(config, field, max(minimum, min(maximum, int(value))))
    for field, minimum, maximum in [
        ("max_position_pct", 0.01, 1.0),
        ("stop_loss_pct", 0.01, 0.5),
        ("take_profit_pct", 0.01, 2.0),
    ]:
        value = payload.get(field)
        if isinstance(value, int | float):
            setattr(config, field, max(minimum, min(maximum, float(value))))
    for field, minimum, maximum in [
        ("min_amount", 0, 10_000_000_000),
        ("min_price", 0, 10000),
        ("max_price", 0, 10000),
    ]:
        value = payload.get(field)
        if isinstance(value, int | float):
            setattr(config, field, Decimal(str(max(minimum, min(maximum, float(value))))))
    if isinstance(payload.get("exclude_st"), bool):
        config.exclude_st = bool(payload["exclude_st"])
    raw_rules = payload.get("rules")
    if isinstance(raw_rules, list):
        for item in raw_rules[:20]:
            if not isinstance(item, dict):
                continue
            rules.append(
                QuantStrategyAssistantRule(
                    kind=str(item.get("kind", "ai")),
                    label=str(item.get("label", "AI规则"))[:60],
                    value=str(item.get("value", ""))[:120],
                )
            )


def _compile_factors(prompt: str, rules: list[QuantStrategyAssistantRule]) -> dict[str, float]:
    lowered = prompt.lower()
    factors: dict[str, float] = {}
    for intent in FACTOR_INTENTS:
        if any(keyword.lower() in lowered for keyword in intent.keywords):
            factors[intent.code] = max(factors.get(intent.code, 0.0), intent.weight)
            rules.append(
                QuantStrategyAssistantRule(
                    kind="factor",
                    label=intent.label,
                    value=f"{intent.code}:{intent.weight:.2f}",
                )
            )
    if ("强势" in prompt or "趋势" in prompt) and "低波动" not in prompt:
        factors.setdefault("amount_rank", 0.08)
        factors.setdefault("sector_strength", 0.08)
    return factors


def _compile_numeric_rules(
    prompt: str,
    config: QuantStrategyConfig,
    rules: list[QuantStrategyAssistantRule],
) -> None:
    top_n = _first_int(prompt, (r"最多\s*(\d+)\s*只", r"选\s*(\d+)\s*只", r"top\s*(\d+)"))
    if top_n:
        config.top_n = max(1, min(50, top_n))
        rules.append(_rule("position", "选股数量", str(config.top_n)))
    max_positions = _first_int(prompt, (r"最大持仓\s*(\d+)", r"持仓\s*(\d+)\s*只"))
    if max_positions:
        config.max_positions = max(1, min(50, max_positions))
        rules.append(_rule("position", "最大持仓", str(config.max_positions)))
    position_pct = _first_percent(
        prompt,
        (r"单票\s*(\d+(?:\.\d+)?)\s*%", r"每只\s*(\d+(?:\.\d+)?)\s*%"),
    )
    if position_pct is not None:
        config.max_position_pct = max(0.01, min(1.0, position_pct))
        rules.append(_rule("position", "单票仓位", f"{config.max_position_pct:.2%}"))
    holding_days = _first_int(prompt, (r"持有\s*(\d+)\s*天", r"持仓\s*(\d+)\s*天"))
    if holding_days:
        config.holding_days = max(1, min(120, holding_days))
        rules.append(_rule("exit", "持有天数", str(config.holding_days)))
    stop_loss = _first_percent(
        prompt,
        (r"止损\s*(\d+(?:\.\d+)?)\s*%", r"亏损\s*(\d+(?:\.\d+)?)\s*%"),
    )
    if stop_loss is not None:
        config.stop_loss_pct = max(0.01, min(0.5, stop_loss))
        rules.append(_rule("exit", "止损", f"{config.stop_loss_pct:.2%}"))
    take_profit = _first_percent(
        prompt,
        (r"止盈\s*(\d+(?:\.\d+)?)\s*%", r"盈利\s*(\d+(?:\.\d+)?)\s*%"),
    )
    if take_profit is not None:
        config.take_profit_pct = max(0.01, min(2.0, take_profit))
        rules.append(_rule("exit", "止盈", f"{config.take_profit_pct:.2%}"))
    amount = _first_money(prompt, (r"成交额(?:大于|超过|高于)?\s*(\d+(?:\.\d+)?)(亿|万)?",))
    if amount:
        config.min_amount = Decimal(str(amount))
        rules.append(_rule("filter", "最小成交额", str(config.min_amount)))
    min_price = _first_money(prompt, (r"股价(?:大于|高于)\s*(\d+(?:\.\d+)?)\s*元",))
    if min_price:
        config.min_price = Decimal(str(min_price))
        rules.append(_rule("filter", "最低股价", str(config.min_price)))
    max_price = _first_money(prompt, (r"股价(?:小于|低于)\s*(\d+(?:\.\d+)?)\s*元",))
    if max_price:
        config.max_price = Decimal(str(max_price))
        rules.append(_rule("filter", "最高股价", str(config.max_price)))


def _compile_boolean_rules(
    prompt: str,
    config: QuantStrategyConfig,
    rules: list[QuantStrategyAssistantRule],
) -> None:
    if "不排除st" in prompt.lower() or "包含st" in prompt.lower():
        config.exclude_st = False
        rules.append(_rule("filter", "ST过滤", "包含ST"))
    elif "排除st" in prompt.lower() or "不要st" in prompt.lower() or "非st" in prompt.lower():
        config.exclude_st = True
        rules.append(_rule("filter", "ST过滤", "排除ST"))


def _validate_config(
    config: QuantStrategyConfig,
    diagnostics: list[str],
    warnings: list[str],
) -> None:
    if config.max_positions > config.top_n:
        diagnostics.append("最大持仓数大于选股数量，实际买入不会超过选股数量。")
    if config.max_position_pct * config.max_positions > 1.2:
        warnings.append("单票仓位与最大持仓组合偏激进，极端情况下接近满仓或超出可用资金。")
    if config.stop_loss_pct >= config.take_profit_pct:
        warnings.append("止损比例大于或等于止盈比例，策略盈亏结构可能不合理。")
    if not config.factors:
        warnings.append("策略没有启用任何因子，回测不会产生有效排序。")


def _normalize_weights(factors: dict[str, float]) -> dict[str, float]:
    total = sum(abs(value) for value in factors.values()) or 1
    return {code: round(value / total, 4) for code, value in factors.items()}


def _python_code(
    name: str,
    description: str,
    config: QuantStrategyConfig,
    rules: list[QuantStrategyAssistantRule],
) -> str:
    factor_lines = "\n".join(
        f"        '{code}': {weight}," for code, weight in config.factors.items()
    )
    rule_lines = "\n".join(f"# - {item.kind}: {item.label} = {item.value}" for item in rules)
    return f'''"""
{name}
{description}

编译说明：
{rule_lines or "# - 使用默认多因子条件"}
"""

def initialize(context):
    context.universe = "all_a"
    context.top_n = {config.top_n}
    context.max_positions = {config.max_positions}
    context.max_position_pct = {config.max_position_pct}
    context.holding_days = {config.holding_days}
    context.stop_loss_pct = {config.stop_loss_pct}
    context.take_profit_pct = {config.take_profit_pct}
    context.min_amount = {float(config.min_amount)}
    context.min_price = {float(config.min_price)}
    context.max_price = {float(config.max_price)}
    context.exclude_st = {config.exclude_st}
    context.factor_weights = {{
{factor_lines}
    }}

def before_trading(context, data):
    context.candidates = data.select(
        universe=context.universe,
        min_amount=context.min_amount,
        min_price=context.min_price,
        max_price=context.max_price,
        exclude_st=context.exclude_st,
    )

def handle_data(context, data):
    ranked = data.rank_by_factors(context.candidates, context.factor_weights)
    targets = ranked[:context.top_n]
    order_target_percent(targets, context.max_position_pct)

def risk_control(context, position, data):
    return (
        position.holding_days >= context.holding_days
        or position.return_rate <= -context.stop_loss_pct
        or position.return_rate >= context.take_profit_pct
    )
'''


def _description(prompt: str, rules: list[QuantStrategyAssistantRule]) -> str:
    summary = "；".join(f"{item.label}={item.value}" for item in rules[:8])
    return f"自然语言策略：{prompt[:180]}。编译规则：{summary or '默认多因子'}"


def _strategy_name(prompt: str, config: QuantStrategyConfig) -> str:
    if "反转" in prompt or "超跌" in prompt:
        return "AI超跌反转策略"
    if "低波动" in prompt or "稳健" in prompt:
        return "AI低波动趋势策略"
    if "板块" in prompt or "主线" in prompt:
        return "AI主线强势策略"
    return f"AI多因子策略 Top{config.top_n}"


def _rule(kind: str, label: str, value: str) -> QuantStrategyAssistantRule:
    return QuantStrategyAssistantRule(kind=kind, label=label, value=value)


def _first_int(prompt: str, patterns: tuple[str, ...]) -> int | None:
    for pattern in patterns:
        match = re.search(pattern, prompt, flags=re.IGNORECASE)
        if match:
            return int(float(match.group(1)))
    return None


def _first_percent(prompt: str, patterns: tuple[str, ...]) -> float | None:
    for pattern in patterns:
        match = re.search(pattern, prompt, flags=re.IGNORECASE)
        if match:
            return float(match.group(1)) / 100
    return None


def _first_money(prompt: str, patterns: tuple[str, ...]) -> float | None:
    for pattern in patterns:
        match = re.search(pattern, prompt, flags=re.IGNORECASE)
        if not match:
            continue
        value = float(match.group(1))
        unit = match.group(2) if len(match.groups()) > 1 else ""
        if unit == "亿":
            return value * 100000000
        if unit == "万":
            return value * 10000
        return value
    return None
