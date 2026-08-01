from fastapi.testclient import TestClient


def test_ai_model_config_defaults_are_masked(client: TestClient) -> None:
    response = client.get("/api/v1/settings/ai-model")

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] == "openai-compatible"
    assert payload["has_api_key"] is False
    assert payload["api_key_masked"] is None
    assert payload["enabled"] is False


def test_ai_model_config_update_does_not_return_secret(client: TestClient) -> None:
    response = client.put(
        "/api/v1/settings/ai-model",
        json={
            "provider": "deepseek",
            "base_url": "https://api.deepseek.com/v1/",
            "model": "deepseek-chat",
            "api_key": "sk-test-secret-1234",
            "temperature": 0.3,
            "max_tokens": 1024,
            "timeout_seconds": 30,
            "enabled": True,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["base_url"] == "https://api.deepseek.com/v1"
    assert payload["has_api_key"] is True
    assert payload["api_key_masked"] == "sk-t****1234"
    assert "sk-test-secret-1234" not in response.text


def test_ai_model_config_test_requires_connection_fields(client: TestClient) -> None:
    response = client.post(
        "/api/v1/settings/ai-model/test",
        json={"base_url": "", "model": "", "api_key": ""},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is False
    assert "API Key" in payload["error"]


def test_database_source_config_defaults_are_masked(client: TestClient) -> None:
    response = client.get("/api/v1/settings/database-source")

    assert response.status_code == 200
    payload = response.json()
    assert payload["engine"] == "mysql8"
    assert payload["host"] == "127.0.0.1"
    assert payload["port"] == 3306
    assert payload["has_password"] is False
    assert payload["password_masked"] is None
    assert payload["enabled"] is False


def test_database_source_config_update_does_not_return_password(
    client: TestClient,
) -> None:
    response = client.put(
        "/api/v1/settings/database-source",
        json={
            "engine": "mysql8",
            "host": "192.168.1.10",
            "port": 3306,
            "database": "trade_prod",
            "username": "trade_user",
            "password": "mysql-secret-1234",
            "charset": "utf8mb4",
            "connect_timeout_seconds": 8,
            "enabled": True,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["host"] == "192.168.1.10"
    assert payload["database"] == "trade_prod"
    assert payload["has_password"] is True
    assert payload["password_masked"] == "mysq****1234"
    assert payload["restart_required"] is True
    assert "mysql-secret-1234" not in response.text


def test_database_source_config_test_requires_connection_fields(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/settings/database-source/test",
        json={"host": "", "database": "", "username": "", "password": ""},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is False
    assert "Password" in payload["error"]
