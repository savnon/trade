from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from trade_workbench.db.session import get_session
from trade_workbench.domain.models import DataDownloadTask, DataDownloadTaskLog
from trade_workbench.domain.schemas import (
    DataCoverageRead,
    DataDownloadTaskCreate,
    DataDownloadTaskDetail,
    DataDownloadTaskLogRead,
    DataDownloadTaskRead,
)
from trade_workbench.services.data_download import DataDownloadError, DataDownloadService

router = APIRouter(prefix="/api/v1/downloads", tags=["downloads"])
SessionDependency = Annotated[Session, Depends(get_session)]


def _service(session: Session) -> DataDownloadService:
    return DataDownloadService(session)


def _task_read(task: DataDownloadTask) -> DataDownloadTaskRead:
    progress = task.completed_items / task.total_items if task.total_items else 0.0
    elapsed = 0.0
    if task.started_at:
        end = task.finished_at or task.updated_at
        elapsed = max(0.0, (end - task.started_at).total_seconds())
    rows_per_second = task.total_rows / elapsed if elapsed > 0 else 0.0
    return DataDownloadTaskRead(
        id=task.id,
        name=task.name,
        provider_name=task.provider_name,
        data_kind=task.data_kind,
        period=task.period,
        start_date=task.start_date,
        end_date=task.end_date,
        incremental=task.incremental,
        resume_enabled=task.resume_enabled,
        force_refresh=task.force_refresh,
        status=task.status,
        total_items=task.total_items,
        completed_items=task.completed_items,
        total_rows=task.total_rows,
        upserted_rows=task.upserted_rows,
        skipped_rows=task.skipped_rows,
        failed_items=task.failed_items,
        current_item=task.current_item,
        checkpoint_json=task.checkpoint_json,
        errors_json=task.errors_json,
        options_json=task.options_json,
        created_at=task.created_at,
        started_at=task.started_at,
        updated_at=task.updated_at,
        finished_at=task.finished_at,
        progress=progress,
        rows_per_second=rows_per_second,
    )


def _task_log_read(log: DataDownloadTaskLog) -> DataDownloadTaskLogRead:
    return DataDownloadTaskLogRead(
        id=log.id,
        task_id=log.task_id,
        level=log.level,
        item=log.item,
        message=log.message,
        total_rows=log.total_rows,
        upserted_rows=log.upserted_rows,
        skipped_rows=log.skipped_rows,
        error=log.error,
        created_at=log.created_at,
    )


def _json_dict(value: str) -> dict:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _task_detail(task: DataDownloadTask, logs: list[DataDownloadTaskLog]) -> DataDownloadTaskDetail:
    checkpoint = _json_dict(task.checkpoint_json)
    base = _task_read(task).model_dump()
    return DataDownloadTaskDetail(
        **base,
        logs=[_task_log_read(log) for log in logs],
        failed_codes=[str(code) for code in checkpoint.get("failed_codes", [])],
        done_codes=[str(code) for code in checkpoint.get("done_codes", [])],
    )


@router.post("/tasks", response_model=DataDownloadTaskRead)
def create_download_task(
    body: DataDownloadTaskCreate,
    session: SessionDependency,
) -> DataDownloadTaskRead:
    try:
        service = _service(session)
        task = service.create_task(
            name=body.name,
            provider_name=body.provider_name,
            data_kind=body.data_kind,
            period=body.period,
            start_date=body.start_date,
            end_date=body.end_date,
            recent_year=body.recent_year,
            codes=body.codes,
            incremental=body.incremental,
            resume_enabled=body.resume_enabled,
            force_refresh=body.force_refresh,
        )
        task = service.run_task(task.id)
    except DataDownloadError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    return _task_read(task)


@router.post("/tasks/{task_id}/resume", response_model=DataDownloadTaskRead)
def resume_download_task(task_id: int, session: SessionDependency) -> DataDownloadTaskRead:
    try:
        task = _service(session).resume_task(task_id)
    except DataDownloadError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    return _task_read(task)


@router.post("/tasks/{task_id}/cancel", response_model=DataDownloadTaskRead)
def cancel_download_task(task_id: int, session: SessionDependency) -> DataDownloadTaskRead:
    try:
        task = _service(session).cancel_task(task_id)
    except DataDownloadError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    return _task_read(task)


@router.post("/tasks/{task_id}/retry-failed", response_model=DataDownloadTaskRead)
def retry_failed_download_task(task_id: int, session: SessionDependency) -> DataDownloadTaskRead:
    try:
        task = _service(session).retry_failed_task(task_id)
    except DataDownloadError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    return _task_read(task)


@router.get("/tasks", response_model=list[DataDownloadTaskRead])
def list_download_tasks(
    session: SessionDependency,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[DataDownloadTaskRead]:
    return [_task_read(task) for task in _service(session).list_tasks(limit=limit)]


@router.get("/tasks/{task_id}", response_model=DataDownloadTaskRead)
def get_download_task(task_id: int, session: SessionDependency) -> DataDownloadTaskRead:
    task = _service(session).get_task(task_id)
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Download task does not exist.",
        )
    return _task_read(task)


@router.get("/tasks/{task_id}/detail", response_model=DataDownloadTaskDetail)
def get_download_task_detail(
    task_id: int,
    session: SessionDependency,
    log_limit: Annotated[int, Query(ge=1, le=1000)] = 300,
) -> DataDownloadTaskDetail:
    service = _service(session)
    task = service.get_task(task_id)
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Download task does not exist.",
        )
    return _task_detail(task, service.list_logs(task_id, limit=log_limit))


@router.get("/tasks/{task_id}/logs", response_model=list[DataDownloadTaskLogRead])
def get_download_task_logs(
    task_id: int,
    session: SessionDependency,
    limit: Annotated[int, Query(ge=1, le=1000)] = 300,
) -> list[DataDownloadTaskLogRead]:
    service = _service(session)
    if service.get_task(task_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Download task does not exist.",
        )
    return [_task_log_read(log) for log in service.list_logs(task_id, limit=limit)]


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_download_task(task_id: int, session: SessionDependency) -> Response:
    try:
        _service(session).delete_task(task_id)
    except DataDownloadError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/coverage", response_model=list[DataCoverageRead])
def get_data_coverage(
    session: SessionDependency,
    period: Annotated[str, Query()] = "daily",
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> list[DataCoverageRead]:
    rows = _service(session).coverage(period=period, limit=limit)
    return [DataCoverageRead(**row.__dict__) for row in rows]
