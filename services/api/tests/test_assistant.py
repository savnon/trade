from fastapi.testclient import TestClient


def test_assistant_chat_falls_back_without_enabled_model(client: TestClient) -> None:
    response = client.post(
        "/api/v1/assistant/chat",
        json={
            "message": "今天市场强不强？",
            "page": "市场",
            "path": "/",
            "history": [],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["used_ai"] is False
    assert payload["model"] == "local-rules"
    assert "AI配置" in payload["answer"]


def test_assistant_chat_can_use_akshare_tool_context(client: TestClient, monkeypatch) -> None:
    from datetime import UTC, datetime
    from decimal import Decimal

    from trade_workbench.api import assistant
    from trade_workbench.providers.base import BarResult, BarRow, DataStatus

    class FakeProvider:
        def fetch_bars(self, code, start, end, period="daily"):
            return BarResult(
                status=DataStatus.OK,
                data=[
                    BarRow(
                        observed_at=datetime(2026, 7, 24, tzinfo=UTC),
                        open=Decimal("10"),
                        high=Decimal("11"),
                        low=Decimal("9.8"),
                        close=Decimal("10.5"),
                        volume=Decimal("10000"),
                        amount=Decimal("100000000"),
                    )
                ],
                source="akshare",
            )

    monkeypatch.setattr(assistant, "AkShareProvider", FakeProvider)

    response = client.post(
        "/api/v1/assistant/chat",
        json={
            "message": "查询 600000 的K线",
            "page": "市场",
            "path": "/",
            "history": [],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["used_ai"] is False
    assert payload["data_sources"] == ["akshare"]
    assert "600000 最新日K" in payload["answer"]
