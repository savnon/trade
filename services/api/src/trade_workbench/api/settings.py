from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from trade_workbench.db.session import get_session
from trade_workbench.domain.models import AIModelConfig
from trade_workbench.domain.schemas import (
    AIModelConfigRead,
    AIModelConfigTestRequest,
    AIModelConfigTestResponse,
    AIModelConfigUpdate,
)
from trade_workbench.services.ai_model_config import (
    OpenAICompatibleClient,
    get_or_create_ai_model_config,
    mask_api_key,
    normalize_base_url,
    test_openai_compatible_client,
)

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])
SessionDependency = Annotated[Session, Depends(get_session)]


def _clamp_config(config: AIModelConfig) -> None:
    config.base_url = normalize_base_url(config.base_url)
    config.provider = config.provider.strip() or "openai-compatible"
    config.model = config.model.strip()
    config.temperature = max(0.0, min(2.0, float(config.temperature)))
    config.max_tokens = max(64, min(32000, int(config.max_tokens)))
    config.timeout_seconds = max(5, min(300, int(config.timeout_seconds)))
    if config.enabled and (not config.base_url or not config.model or not config.api_key):
        config.enabled = False


def _read(config: AIModelConfig) -> AIModelConfigRead:
    return AIModelConfigRead(
        id=config.id,
        provider=config.provider,
        base_url=config.base_url,
        model=config.model,
        api_key_masked=mask_api_key(config.api_key),
        has_api_key=bool(config.api_key),
        temperature=config.temperature,
        max_tokens=config.max_tokens,
        timeout_seconds=config.timeout_seconds,
        enabled=config.enabled,
        created_at=config.created_at,
        updated_at=config.updated_at,
    )


@router.get("/ai-model", response_model=AIModelConfigRead)
def get_ai_model_config(session: SessionDependency) -> AIModelConfigRead:
    return _read(get_or_create_ai_model_config(session))


@router.put("/ai-model", response_model=AIModelConfigRead)
def update_ai_model_config(
    payload: AIModelConfigUpdate,
    session: SessionDependency,
) -> AIModelConfigRead:
    config = get_or_create_ai_model_config(session)
    config.provider = payload.provider
    config.base_url = payload.base_url
    config.model = payload.model
    config.temperature = payload.temperature
    config.max_tokens = payload.max_tokens
    config.timeout_seconds = payload.timeout_seconds
    config.enabled = payload.enabled
    if payload.clear_api_key:
        config.api_key = None
    elif payload.api_key is not None and payload.api_key.strip():
        config.api_key = payload.api_key.strip()
    _clamp_config(config)
    config.updated_at = datetime.now(UTC)
    session.commit()
    session.refresh(config)
    return _read(config)


@router.post("/ai-model/test", response_model=AIModelConfigTestResponse)
def test_ai_model_config(
    payload: AIModelConfigTestRequest,
    session: SessionDependency,
) -> AIModelConfigTestResponse:
    config = get_or_create_ai_model_config(session)
    provider = (payload.provider if payload.provider is not None else config.provider).strip()
    base_url = normalize_base_url(
        payload.base_url if payload.base_url is not None else config.base_url
    )
    model = (payload.model if payload.model is not None else config.model).strip()
    api_key = (
        payload.api_key.strip()
        if payload.api_key and payload.api_key.strip()
        else config.api_key
    )
    temperature = payload.temperature if payload.temperature is not None else config.temperature
    max_tokens = payload.max_tokens if payload.max_tokens is not None else config.max_tokens
    timeout_seconds = (
        payload.timeout_seconds
        if payload.timeout_seconds is not None
        else config.timeout_seconds
    )

    started = datetime.now(UTC)
    if not base_url or not model or not api_key:
        return AIModelConfigTestResponse(
            success=False,
            provider=provider or "openai-compatible",
            model=model,
            latency_ms=0,
            response_preview="",
            error="请先填写 Base URL、模型名称和 API Key。",
        )

    client = OpenAICompatibleClient(
        provider=provider or "openai-compatible",
        base_url=base_url,
        model=model,
        api_key=api_key,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout_seconds=timeout_seconds,
    )
    try:
        latency_ms, preview = test_openai_compatible_client(client)
        return AIModelConfigTestResponse(
            success=True,
            provider=client.provider,
            model=client.model,
            latency_ms=latency_ms,
            response_preview=preview,
        )
    except Exception as exc:
        return AIModelConfigTestResponse(
            success=False,
            provider=client.provider,
            model=client.model,
            latency_ms=int((datetime.now(UTC) - started).total_seconds() * 1000),
            response_preview="",
            error=str(exc)[:500],
        )
