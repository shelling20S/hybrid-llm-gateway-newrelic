from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture(autouse=True)
def disable_simulated_latency(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIMULATE_LATENCY", "false")


@pytest.fixture
def client() -> TestClient:
    return TestClient(main.app)


def test_estimate_input_tokens_ascii_and_japanese() -> None:
    assert main.estimate_input_tokens("a") == 1
    assert main.estimate_input_tokens("abcdefgh") == 2
    assert main.estimate_input_tokens("日本語テスト") == 6


def test_estimate_cost() -> None:
    assert main.estimate_cost("local", 1000, 1000) == 0.0
    assert main.estimate_cost("cloud", 1_000_000, 1_000_000) == 0.5
    assert main.estimate_cost("unknown", 1_000_000, 0) == 0.1


def test_decide_route_boundaries() -> None:
    assert main.decide_route(main.ChatRequest(prompt="a" * 200)) == (
        "local",
        main.LOCAL_MODEL,
        "short_prompt_local",
    )
    assert main.decide_route(main.ChatRequest(prompt="a" * 201)) == (
        "cloud",
        main.CLOUD_MODEL,
        "prompt_length",
    )
    assert main.decide_route(main.ChatRequest(prompt="short", force_cloud=True)) == (
        "cloud",
        main.CLOUD_MODEL,
        "force_cloud",
    )


def test_chat_local_route_success(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    add_attrs = MagicMock()
    record_event = MagicMock()
    monkeypatch.setattr(main.newrelic.agent, "add_custom_attributes", add_attrs)
    monkeypatch.setattr(main.newrelic.agent, "record_custom_event", record_event)

    response = client.post("/v1/chat", json={"prompt": "短い質問", "force_cloud": False})

    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "local"
    assert body["model"] == main.LOCAL_MODEL
    assert body["cost_usd"] == 0.0

    add_attrs.assert_called_once()
    record_event.assert_called_once()
    event_name, event_params = record_event.call_args.args
    assert event_name == "LlmRouteMetrics"
    assert event_params["status"] == "success"
    assert event_params["provider"] == "local"
    assert event_params["route_reason"] == "short_prompt_local"


def test_chat_cloud_route_by_length(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    record_event = MagicMock()
    monkeypatch.setattr(main.newrelic.agent, "record_custom_event", record_event)

    response = client.post("/v1/chat", json={"prompt": "あ" * 205, "force_cloud": False})

    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "cloud"
    assert body["model"] == main.CLOUD_MODEL
    assert body["cost_usd"] > 0.0

    _, event_params = record_event.call_args.args
    assert event_params["route_reason"] == "prompt_length"


def test_chat_validation_error_on_empty_prompt(client: TestClient) -> None:
    response = client.post("/v1/chat", json={"prompt": ""})
    assert response.status_code == 422


def test_chat_simulated_error_records_metrics_and_notices_error(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    record_event = MagicMock()
    notice_error = MagicMock()
    monkeypatch.setattr(main.newrelic.agent, "record_custom_event", record_event)
    monkeypatch.setattr(main.newrelic.agent, "notice_error", notice_error)

    response = client.post(
        "/v1/chat",
        json={"prompt": "__SIMULATE_ERROR__", "force_cloud": True},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == "Upstream LLM backend request failed"

    notice_error.assert_called_once_with()
    record_event.assert_called_once()
    event_name, event_params = record_event.call_args.args
    assert event_name == "LlmRouteMetrics"
    assert event_params["status"] == "error"
    assert event_params["error_type"] == "ConnectionError"
    assert event_params["provider"] == "cloud"
    assert "latency_ms" in event_params
