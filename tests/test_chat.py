from unittest.mock import Mock

import litellm
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.models_config import (
    AliasConfig,
    ModelsConfig,
    ProviderConfig,
    load_models_config,
)
from app.routing import resolve_alias

client = TestClient(app)
AUTH_HEADERS = {"Authorization": "Bearer test-gateway-key"}
CHAT_BODY = {
    "model": "local",
    "messages": [{"role": "user", "content": "hello"}],
}


@pytest.fixture(autouse=True)
def gateway_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GATEWAY_API_KEY", "test-gateway-key")


def test_models_lists_configured_public_aliases() -> None:
    response = client.get("/v1/models", headers=AUTH_HEADERS)

    assert response.status_code == 200
    assert {model["id"] for model in response.json()["data"]} == {
        "rapido",
        "raciocinio",
        "local",
    }


def test_unknown_model_returns_openai_model_not_found() -> None:
    response = client.post(
        "/v1/chat/completions",
        headers=AUTH_HEADERS,
        json={**CHAT_BODY, "model": "unknown"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "model_not_found"


@pytest.mark.parametrize("data_class", [None, "invalid", "PRIVATE"])
def test_missing_or_invalid_data_class_is_private(
    data_class: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    completion = Mock(
        return_value={
            "id": "chatcmpl-test",
            "created": 1,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": "safe"},
                    "finish_reason": "stop",
                }
            ],
            "usage": None,
        }
    )
    monkeypatch.setattr("app.main.litellm.completion", completion)
    headers = dict(AUTH_HEADERS)
    if data_class is not None:
        headers["X-Data-Class"] = data_class

    response = client.post("/v1/chat/completions", headers=headers, json=CHAT_BODY)

    assert response.status_code == 200
    assert completion.call_args.kwargs["model"] == "ollama/llama3.1:8b"


@pytest.mark.parametrize("alias", ["rapido", "raciocinio"])
def test_alias_without_eligible_candidate_returns_503(
    alias: str,
) -> None:
    response = client.post(
        "/v1/chat/completions",
        headers=AUTH_HEADERS,
        json={**CHAT_BODY, "model": alias},
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "model_unavailable"


def test_streaming_is_rejected_without_calling_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    completion = Mock()
    monkeypatch.setattr("app.main.litellm.completion", completion)

    response = client.post(
        "/v1/chat/completions",
        headers=AUTH_HEADERS,
        json={**CHAT_BODY, "stream": True},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "stream_not_supported"
    completion.assert_not_called()


def test_chat_calls_litellm_with_local_model_and_no_streaming(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    completion = Mock(
        return_value={
            "id": "chatcmpl-test",
            "created": 1,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": "hello"},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }
    )
    monkeypatch.setattr("app.main.litellm.completion", completion)

    response = client.post("/v1/chat/completions", headers=AUTH_HEADERS, json=CHAT_BODY)

    assert response.status_code == 200
    assert response.json()["model"] == "local"
    assert response.json()["choices"][0]["message"]["content"] == "hello"
    completion.assert_called_once()
    assert completion.call_args.kwargs["model"] == "ollama/llama3.1:8b"
    assert completion.call_args.kwargs["stream"] is False
    assert completion.call_args.kwargs["api_base"] == "http://127.0.0.1:11434"


def test_chat_accepts_single_text_content_part(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    completion = Mock(
        return_value={
            "choices": [
                {
                    "message": {"role": "assistant", "content": "response"},
                    "finish_reason": "stop",
                }
            ]
        }
    )
    monkeypatch.setattr("app.main.litellm.completion", completion)

    response = client.post(
        "/v1/chat/completions",
        headers=AUTH_HEADERS,
        json={
            **CHAT_BODY,
            "messages": [
                {
                    "role": "user",
                    "content": [{"type": "text", "text": "hello"}],
                }
            ],
        },
    )

    assert response.status_code == 200
    assert completion.call_args.kwargs["messages"][0]["content"] == "hello"


def test_chat_concatenates_multiple_text_parts_in_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    completion = Mock(
        return_value={
            "choices": [
                {
                    "message": {"role": "assistant", "content": "response"},
                    "finish_reason": "stop",
                }
            ]
        }
    )
    monkeypatch.setattr("app.main.litellm.completion", completion)

    response = client.post(
        "/v1/chat/completions",
        headers=AUTH_HEADERS,
        json={
            **CHAT_BODY,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "first "},
                        {"type": "text", "text": "second"},
                    ],
                }
            ],
        },
    )

    assert response.status_code == 200
    assert completion.call_args.kwargs["messages"][0]["content"] == "first second"


@pytest.mark.parametrize(
    "content",
    [
        [{"type": "image_url", "image_url": {"url": "https://example.invalid/x.png"}}],
        [],
        [{"type": "text"}],
        [{"type": "text", "text": 12}],
        [{"type": "text", "text": "valid", "extra": "not-allowed"}],
    ],
)
def test_chat_rejects_invalid_content_parts(content: object) -> None:
    response = client.post(
        "/v1/chat/completions",
        headers=AUTH_HEADERS,
        json={
            **CHAT_BODY,
            "messages": [{"role": "user", "content": content}],
        },
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert "content" in response.json()["error"]["message"].lower()


def test_concatenated_text_content_is_not_logged(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    concatenated_text = "private text-part marker"
    completion = Mock(
        return_value={
            "choices": [
                {
                    "message": {"role": "assistant", "content": "response marker"},
                    "finish_reason": "stop",
                }
            ]
        }
    )
    monkeypatch.setattr("app.main.litellm.completion", completion)

    response = client.post(
        "/v1/chat/completions",
        headers=AUTH_HEADERS,
        json={
            **CHAT_BODY,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "private "},
                        {"type": "text", "text": "text-part marker"},
                    ],
                }
            ],
        },
    )

    assert response.status_code == 200
    assert concatenated_text not in caplog.text
    assert "response marker" not in caplog.text


def test_provider_failure_returns_sanitized_error_without_echoing_content(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_prompt = "prompt-secret-marker"
    completion = Mock(
        side_effect=litellm.exceptions.APIConnectionError(
            message=f"failure with {secret_prompt}",
            llm_provider="ollama",
            model="llama3.1:8b",
        )
    )
    monkeypatch.setattr("app.main.litellm.completion", completion)

    response = client.post(
        "/v1/chat/completions",
        headers=AUTH_HEADERS,
        json={**CHAT_BODY, "messages": [{"role": "user", "content": secret_prompt}]},
    )

    assert response.status_code == 503
    assert secret_prompt not in response.text
    assert "RuntimeError" not in response.text


def test_chat_endpoints_require_authentication() -> None:
    models_response = client.get("/v1/models")
    chat_response = client.post("/v1/chat/completions", json=CHAT_BODY)

    assert models_response.status_code == 401
    assert chat_response.status_code == 401


def test_chat_endpoints_reject_invalid_authentication() -> None:
    headers = {"Authorization": "Bearer invalid-key"}
    models_response = client.get("/v1/models", headers=headers)
    chat_response = client.post(
        "/v1/chat/completions", headers=headers, json=CHAT_BODY
    )

    assert models_response.status_code == 401
    assert chat_response.status_code == 401
    assert "invalid-key" not in models_response.text
    assert "invalid-key" not in chat_response.text


def test_unknown_data_class_is_private_and_prompt_is_not_logged(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_prompt = "private-prompt-marker"
    completion = Mock(
        return_value={
            "choices": [
                {
                    "message": {"role": "assistant", "content": "response-marker"},
                    "finish_reason": "stop",
                }
            ]
        }
    )
    monkeypatch.setattr("app.main.litellm.completion", completion)

    response = client.post(
        "/v1/chat/completions",
        headers={**AUTH_HEADERS, "X-Data-Class": "unknown"},
        json={**CHAT_BODY, "messages": [{"role": "user", "content": secret_prompt}]},
    )

    assert response.status_code == 200
    assert completion.call_args.kwargs["model"] == "ollama/llama3.1:8b"
    assert secret_prompt not in caplog.text
    assert "response-marker" not in caplog.text
    assert "test-gateway-key" not in caplog.text


def test_cloud_providers_are_not_configured() -> None:
    config = load_models_config()

    assert set(config.providers) == {"ollama_local"}
    assert all(provider.provider == "ollama" for provider in config.providers.values())


def test_private_data_cannot_route_to_remote_provider() -> None:
    config = ModelsConfig(
        aliases={"local": AliasConfig(min_tier="T3", candidates=["remote"])},
        providers={
            "remote": ProviderConfig(
                provider="openai",
                model="remote-model",
                base_url="https://provider.invalid",
                tier="T1",
                data_classes=["private"],
                enabled=True,
            )
        },
    )

    with pytest.raises(HTTPException) as error:
        resolve_alias(config, "local", "private")

    assert error.value.status_code == 503


def test_private_data_rejects_non_loopback_ollama_endpoint() -> None:
    config = ModelsConfig(
        aliases={"local": AliasConfig(min_tier="T3", candidates=["ollama"])},
        providers={
            "ollama": ProviderConfig(
                provider="ollama",
                model="llama3.1:8b",
                base_url="http://ollama.internal:11434",
                tier="T3",
                data_classes=["private"],
                enabled=True,
            )
        },
    )

    with pytest.raises(HTTPException) as error:
        resolve_alias(config, "local", "private")

    assert error.value.status_code == 503


def test_litellm_message_logging_is_disabled() -> None:
    assert litellm.turn_off_message_logging is True
    assert litellm.set_verbose is False
