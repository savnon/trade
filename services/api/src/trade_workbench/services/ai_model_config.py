from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from trade_workbench.domain.models import AIModelConfig


def mask_api_key(value: str | None) -> str | None:
    if not value:
        return None
    if len(value) <= 8:
        return f"{value[:2]}****"
    return f"{value[:4]}****{value[-4:]}"


def normalize_base_url(value: str) -> str:
    return value.strip().rstrip("/")


def default_ai_model_config() -> AIModelConfig:
    now = datetime.now(UTC)
    return AIModelConfig(
        id=1,
        provider="openai-compatible",
        base_url="https://api.deepseek.com/v1",
        model="deepseek-chat",
        api_key=None,
        temperature=0.2,
        max_tokens=2000,
        timeout_seconds=60,
        enabled=False,
        created_at=now,
        updated_at=now,
    )


def get_or_create_ai_model_config(session: Session) -> AIModelConfig:
    config = session.get(AIModelConfig, 1)
    if config:
        return config
    config = default_ai_model_config()
    session.add(config)
    session.commit()
    session.refresh(config)
    return config


def get_enabled_ai_model_config(session: Session) -> AIModelConfig | None:
    config = session.scalars(
        select(AIModelConfig).where(AIModelConfig.enabled.is_(True)).order_by(AIModelConfig.id)
    ).first()
    if not config or not config.base_url or not config.model or not config.api_key:
        return None
    return config


@dataclass(frozen=True)
class OpenAICompatibleClient:
    provider: str
    base_url: str
    model: str
    api_key: str
    temperature: float = 0.2
    max_tokens: int = 2000
    timeout_seconds: int = 60

    @classmethod
    def from_config(cls, config: AIModelConfig) -> OpenAICompatibleClient:
        if not config.api_key:
            raise ValueError("API key is empty")
        return cls(
            provider=config.provider,
            base_url=config.base_url,
            model=config.model,
            api_key=config.api_key,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
            timeout_seconds=config.timeout_seconds,
        )

    def analyze(self, prompt: str) -> str:
        return self.chat(
            [
                {
                    "role": "system",
                    "content": (
                        "You are an A-share short-term trading research assistant. "
                        "Return compact valid JSON only."
                    ),
                },
                {"role": "user", "content": prompt},
            ]
        )

    def chat(self, messages: list[dict[str, str]]) -> str:
        url = f"{normalize_base_url(self.base_url)}/chat/completions"
        body = {
            "model": self.model.strip(),
            "messages": messages,
            "temperature": max(0.0, min(2.0, float(self.temperature))),
            "max_tokens": max(64, min(32000, int(self.max_tokens))),
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=max(5, int(self.timeout_seconds))) as res:
                payload: dict[str, Any] = json.loads(res.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            error_body = exc.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"HTTP {exc.code}: {error_body}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(str(exc.reason)) from exc

        choices = payload.get("choices")
        if not choices:
            raise RuntimeError("Model response has no choices")
        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("Model response content is empty")
        return content.strip()


def test_openai_compatible_client(client: OpenAICompatibleClient) -> tuple[int, str]:
    started = time.perf_counter()
    content = client.chat(
        [
            {
                "role": "system",
                "content": "Return one short Chinese sentence. Do not include secrets.",
            },
            {"role": "user", "content": "请用一句话说明模型连接正常。"},
        ]
    )
    latency_ms = int((time.perf_counter() - started) * 1000)
    return latency_ms, content[:300]
