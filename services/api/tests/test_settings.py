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
