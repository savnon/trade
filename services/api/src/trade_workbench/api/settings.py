from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import quote_plus

from fastapi import APIRouter, Depends
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from trade_workbench.db.session import get_session
from trade_workbench.domain.models import AIModelConfig, DatabaseSourceConfig
from trade_workbench.domain.schemas import (
    AIModelConfigRead,
    AIModelConfigTestRequest,
    AIModelConfigTestResponse,
    AIModelConfigUpdate,
    DatabaseSourceConfigRead,
    DatabaseSourceConfigTestRequest,
    DatabaseSourceConfigTestResponse,
    DatabaseSourceConfigUpdate,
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


def _mask_secret(value: str | None) -> str | None:
    if not value:
        return None
    if len(value) <= 8:
        return f"{value[:1]}****{value[-1:]}"
    return f"{value[:4]}****{value[-4:]}"


def _mysql_url(
    host: str,
    port: int,
    database: str,
    username: str,
    password: str | None,
    charset: str,
    masked: bool = False,
) -> str:
    password_part = "****" if masked and password else quote_plus(password or "")
    user_part = quote_plus(username)
    charset_part = quote_plus(charset or "utf8mb4")
    database_part = quote_plus(database)
    return (
        f"mysql+pymysql://{user_part}:{password_part}@{host}:{port}/"
        f"{database_part}?charset={charset_part}"
    )


def _clamp_database_config(config: DatabaseSourceConfig) -> None:
    config.engine = "mysql8"
    config.host = config.host.strip() or "127.0.0.1"
    config.port = max(1, min(65535, int(config.port or 3306)))
    config.database = config.database.strip() or "trade"
    config.username = config.username.strip() or "root"
    config.charset = config.charset.strip() or "utf8mb4"
    config.connect_timeout_seconds = max(1, min(60, int(config.connect_timeout_seconds or 5)))
    if config.enabled and not config.password:
        config.enabled = False


def get_or_create_database_source_config(session: Session) -> DatabaseSourceConfig:
    config = session.get(DatabaseSourceConfig, 1)
    if config:
        return config
    now = datetime.now(UTC)
    config = DatabaseSourceConfig(
        id=1,
        engine="mysql8",
        host="127.0.0.1",
        port=3306,
        database="trade",
        username="root",
        password=None,
        charset="utf8mb4",
        connect_timeout_seconds=5,
        enabled=False,
        created_at=now,
        updated_at=now,
    )
    session.add(config)
    session.commit()
    session.refresh(config)
    return config


def _database_read(config: DatabaseSourceConfig) -> DatabaseSourceConfigRead:
    url_preview = _mysql_url(
        host=config.host,
        port=config.port,
        database=config.database,
        username=config.username,
        password=config.password,
        charset=config.charset,
        masked=True,
    )
    return DatabaseSourceConfigRead(
        id=config.id,
        engine=config.engine,
        host=config.host,
        port=config.port,
        database=config.database,
        username=config.username,
        password_masked=_mask_secret(config.password),
        has_password=bool(config.password),
        charset=config.charset,
        connect_timeout_seconds=config.connect_timeout_seconds,
        enabled=config.enabled,
        sqlalchemy_url_preview=url_preview,
        restart_required=config.enabled,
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


@router.get("/database-source", response_model=DatabaseSourceConfigRead)
def get_database_source_config(session: SessionDependency) -> DatabaseSourceConfigRead:
    return _database_read(get_or_create_database_source_config(session))


@router.put("/database-source", response_model=DatabaseSourceConfigRead)
def update_database_source_config(
    payload: DatabaseSourceConfigUpdate,
    session: SessionDependency,
) -> DatabaseSourceConfigRead:
    config = get_or_create_database_source_config(session)
    config.engine = payload.engine
    config.host = payload.host
    config.port = payload.port
    config.database = payload.database
    config.username = payload.username
    config.charset = payload.charset
    config.connect_timeout_seconds = payload.connect_timeout_seconds
    config.enabled = payload.enabled
    if payload.clear_password:
        config.password = None
    elif payload.password is not None and payload.password.strip():
        config.password = payload.password.strip()
    _clamp_database_config(config)
    config.updated_at = datetime.now(UTC)
    session.commit()
    session.refresh(config)
    return _database_read(config)


@router.post("/database-source/test", response_model=DatabaseSourceConfigTestResponse)
def test_database_source_config(
    payload: DatabaseSourceConfigTestRequest,
    session: SessionDependency,
) -> DatabaseSourceConfigTestResponse:
    config = get_or_create_database_source_config(session)
    engine_name = (payload.engine if payload.engine is not None else config.engine).strip()
    host = (payload.host if payload.host is not None else config.host).strip()
    port = payload.port if payload.port is not None else config.port
    database = (payload.database if payload.database is not None else config.database).strip()
    username = (payload.username if payload.username is not None else config.username).strip()
    password = (
        payload.password.strip()
        if payload.password and payload.password.strip()
        else config.password
    )
    charset = (payload.charset if payload.charset is not None else config.charset).strip()
    timeout_seconds = (
        payload.connect_timeout_seconds
        if payload.connect_timeout_seconds is not None
        else config.connect_timeout_seconds
    )
    started = datetime.now(UTC)
    if engine_name != "mysql8":
        return DatabaseSourceConfigTestResponse(
            success=False,
            engine=engine_name or "mysql8",
            host=host,
            port=port,
            database=database,
            latency_ms=0,
            error="当前只支持 MySQL 8 数据源。",
        )
    if not host or not port or not database or not username or not password:
        return DatabaseSourceConfigTestResponse(
            success=False,
            engine="mysql8",
            host=host or "-",
            port=port or 3306,
            database=database or "-",
            latency_ms=0,
            error="请先填写 Host、Port、Database、Username 和 Password。",
        )

    url = _mysql_url(host, port, database, username, password, charset, masked=False)
    try:
        test_engine = create_engine(
            url,
            connect_args={"connect_timeout": max(1, min(60, int(timeout_seconds or 5)))},
            pool_pre_ping=True,
        )
        with test_engine.connect() as connection:
            row = connection.execute(text("SELECT VERSION()")).first()
            version = str(row[0]) if row else None
        test_engine.dispose()
        return DatabaseSourceConfigTestResponse(
            success=True,
            engine="mysql8",
            host=host,
            port=port,
            database=database,
            latency_ms=int((datetime.now(UTC) - started).total_seconds() * 1000),
            server_version=version,
            dialect="mysql+pymysql",
        )
    except Exception as exc:
        return DatabaseSourceConfigTestResponse(
            success=False,
            engine="mysql8",
            host=host,
            port=port,
            database=database,
            latency_ms=int((datetime.now(UTC) - started).total_seconds() * 1000),
            error=str(exc)[:500],
        )
