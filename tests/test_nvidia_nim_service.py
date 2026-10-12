from unittest.mock import Mock

import httpx

from inference.services import ModelManager, NvidiaNimTextService


def test_nvidia_nim_service_sends_chat_history_and_returns_content(monkeypatch):
    response = Mock()
    response.json.return_value = {
        "choices": [{"message": {"content": "Hello from Nemotron."}}]
    }
    post = Mock(return_value=response)
    monkeypatch.setattr("inference.services.httpx.post", post)

    service = NvidiaNimTextService(
        model_id="nvidia/nemotron-3.5-lightning-30b-a3b",
        api_key="test-key",
        chat_template_kwargs={"enable_thinking": False},
    )
    result = service.generate(
        system_prompt="Be concise.",
        user_input="How are you?",
        history=[("Hi", "Hello")],
        max_new_tokens=128,
        temperature=0.4,
    )

    assert result == "Hello from Nemotron."
    request = post.call_args
    assert request.args[0].endswith("/chat/completions")
    assert request.kwargs["headers"]["Authorization"] == "Bearer test-key"
    assert request.kwargs["json"]["model"] == "nvidia/nemotron-3.5-lightning-30b-a3b"
    assert request.kwargs["json"]["messages"] == [
        {"role": "system", "content": "Be concise."},
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "Hello"},
        {"role": "user", "content": "How are you?"},
    ]
    assert request.kwargs["json"]["max_tokens"] == 128
    assert request.kwargs["json"]["temperature"] == 0.4
    assert request.kwargs["json"]["chat_template_kwargs"] == {"enable_thinking": False}
    response.raise_for_status.assert_called_once_with()


def test_nvidia_nim_service_reports_http_status_without_response_body(monkeypatch):
    response = httpx.Response(401, request=httpx.Request("POST", "https://nim.test"))
    monkeypatch.setattr("inference.services.httpx.post", Mock(return_value=response))
    service = NvidiaNimTextService(model_id="test-model", api_key="test-key")

    try:
        service.generate("system", "hello")
    except RuntimeError as error:
        assert str(error) == "NVIDIA NIM chat completion failed (HTTP 401)"
    else:
        raise AssertionError("Expected an HTTP error")


def test_model_manager_selects_nim_for_conversation_and_survey_only(tmp_path, monkeypatch):
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        "models:\n"
        "  text:\n"
        "    provider: qwen3\n"
        "    path: ./models/Qwen3-4B-FP8\n"
        "  conversation:\n"
        "    provider: nvidia_nim\n"
        "    model: nvidia/nemotron-3.5-lightning-30b-a3b\n"
        "  survey:\n"
        "    provider: nvidia_nim\n"
        "    model: nvidia/nemotron-3.5-lightning-30b-a3b\n",
        encoding="utf-8",
    )
    qwen_service = object()
    conversation_nim_service = object()
    survey_nim_service = object()
    qwen_factory = Mock(return_value=qwen_service)
    nim_factory = Mock(side_effect=[conversation_nim_service, survey_nim_service])
    monkeypatch.setattr("inference.services.Qwen3TextService", qwen_factory)
    monkeypatch.setattr("inference.services.NvidiaNimTextService", nim_factory)

    manager = ModelManager(config_path=str(config_path))

    assert manager.text_service() is qwen_service
    assert manager.conversation_text_service() is conversation_nim_service
    assert manager.survey_text_service() is survey_nim_service
    qwen_factory.assert_called_once()
    assert nim_factory.call_count == 2


def test_model_manager_can_switch_conversation_back_to_shared_qwen(tmp_path, monkeypatch):
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        "models:\n"
        "  text:\n"
        "    provider: qwen3\n"
        "    path: ./models/Qwen3-4B-FP8\n"
        "  conversation:\n"
        "    provider: qwen3\n"
        "    path: ./models/Qwen3-4B-FP8\n",
        encoding="utf-8",
    )
    qwen_service = object()
    qwen_factory = Mock(return_value=qwen_service)
    monkeypatch.setattr("inference.services.Qwen3TextService", qwen_factory)
    manager = ModelManager(config_path=str(config_path))

    assert manager.conversation_text_service() is manager.text_service()
    qwen_factory.assert_called_once()