from fastapi.testclient import TestClient


def test_health_returns_versioned_service_status(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "trade-workbench-api"
    assert payload["version"] == "0.1.0"
    assert payload["timestamp"].endswith("Z")
    assert payload["database"] == {"status": "ok", "dialect": "sqlite"}
