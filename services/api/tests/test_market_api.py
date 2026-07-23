from fastapi.testclient import TestClient


def test_list_securities_is_empty_without_data(client: TestClient) -> None:
    response = client.get("/api/v1/securities")

    assert response.status_code == 200
    assert response.json() == []


def test_market_queries_return_seeded_facts(
    client: TestClient, seeded_market: None
) -> None:
    securities_response = client.get("/api/v1/securities")
    security_response = client.get("/api/v1/securities/600000")
    snapshot_response = client.get("/api/v1/market/snapshots/2026-07-21")

    assert securities_response.status_code == 200
    assert securities_response.json()[0]["name"] == "浦发银行"
    assert security_response.status_code == 200
    assert security_response.json()["exchange"] == "SSE"
    assert snapshot_response.status_code == 200
    assert snapshot_response.json()["emotion"] == "repair"
    assert snapshot_response.json()["limit_up_count"] == 42


def test_missing_market_fact_returns_404(client: TestClient) -> None:
    security_response = client.get("/api/v1/securities/999999")
    snapshot_response = client.get("/api/v1/market/snapshots/2026-07-20")

    assert security_response.status_code == 404
    assert security_response.json()["detail"] == "证券不存在"
    assert snapshot_response.status_code == 404
    assert snapshot_response.json()["detail"] == "市场快照不存在"
