import json
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.fake_provider import FakeProvider
from trade_workbench.domain.models import DataDownloadTask, DownloadDataKind, DownloadTaskStatus
from trade_workbench.services.data_download import ProviderFactory


@pytest.fixture(autouse=True)
def use_mock_provider_for_akshare(monkeypatch: pytest.MonkeyPatch) -> None:
    def create_provider(self: ProviderFactory, name: str) -> FakeProvider:
        assert name == "akshare"
        return FakeProvider()

    monkeypatch.setattr(ProviderFactory, "create", create_provider)


def test_download_task_runs_recent_year_with_real_provider_slot(client: TestClient) -> None:
    response = client.post(
        "/api/v1/downloads/tasks",
        json={
            "name": "测试区间下载",
            "provider_name": "akshare",
            "data_kind": "all",
            "period": "daily",
            "start_date": "2026-07-21",
            "end_date": "2026-07-24",
            "recent_year": False,
            "codes": ["000001", "600000"],
            "incremental": True,
            "resume_enabled": True,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    assert payload["completed_items"] >= 2
    assert payload["upserted_rows"] > 0
    assert payload["progress"] >= 1

    tasks = client.get("/api/v1/downloads/tasks").json()
    assert tasks[0]["name"] == "测试区间下载"

    coverage = client.get("/api/v1/downloads/coverage?period=daily").json()
    codes = {item["security_code"] for item in coverage}
    assert {"000001", "600000"}.issubset(codes)


def test_download_task_incremental_skips_existing_rows(client: TestClient) -> None:
    body = {
        "provider_name": "akshare",
        "data_kind": "bars",
        "period": "daily",
        "start_date": "2026-07-21",
        "end_date": "2026-07-24",
        "recent_year": False,
        "codes": ["000001"],
        "incremental": True,
    }
    first = client.post("/api/v1/downloads/tasks", json=body)
    second = client.post("/api/v1/downloads/tasks", json=body)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["upserted_rows"] > 0
    assert second.json()["upserted_rows"] == 0
    assert second.json()["skipped_rows"] >= 0


def test_download_task_defaults_to_recent_year(client: TestClient) -> None:
    response = client.post(
        "/api/v1/downloads/tasks",
        json={
            "provider_name": "akshare",
            "data_kind": "securities",
            "recent_year": True,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert date.fromisoformat(payload["end_date"]) > date.fromisoformat(payload["start_date"])


def test_download_task_detail_logs_and_failed_retry(client: TestClient) -> None:
    response = client.post(
        "/api/v1/downloads/tasks",
        json={
            "provider_name": "akshare",
            "data_kind": "bars",
            "period": "daily",
            "start_date": "2026-07-21",
            "end_date": "2026-07-24",
            "recent_year": False,
            "codes": ["999999"],
            "incremental": True,
            "resume_enabled": True,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "failed"
    task_id = payload["id"]

    detail = client.get(f"/api/v1/downloads/tasks/{task_id}/detail").json()
    assert detail["failed_codes"] == ["999999"]
    assert any(log["level"] == "error" for log in detail["logs"])

    logs = client.get(f"/api/v1/downloads/tasks/{task_id}/logs?limit=5").json()
    assert logs

    retry = client.post(f"/api/v1/downloads/tasks/{task_id}/retry-failed")
    assert retry.status_code == 200
    assert retry.json()["status"] == "failed"


def test_download_task_cancel_and_delete(client: TestClient, db_session: Session) -> None:
    now = datetime(2026, 7, 25, tzinfo=UTC)
    task = DataDownloadTask(
        name="pending task",
        provider_name="akshare",
        data_kind=DownloadDataKind.BARS,
        period="daily",
        start_date=date(2026, 7, 21),
        end_date=date(2026, 7, 24),
        incremental=True,
        resume_enabled=True,
        force_refresh=False,
        status=DownloadTaskStatus.PENDING,
        options_json=json.dumps({"codes": ["000001"]}),
        created_at=now,
        updated_at=now,
    )
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)

    cancelled = client.post(f"/api/v1/downloads/tasks/{task.id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    deleted = client.delete(f"/api/v1/downloads/tasks/{task.id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/downloads/tasks/{task.id}").status_code == 404
