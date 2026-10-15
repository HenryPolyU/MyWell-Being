from unittest.mock import Mock

import httpx

from inference.services import LazyQwen3TextService, ModelManager, NvidiaNimTextService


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


def test_nvidia_nim_service_runs_web_search_tool_and_collects_citations(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-key")
    tool_response = Mock()
    tool_response.json.return_value = {
        "choices": [{
            "message": {
                "content": None,
                "tool_calls": [{
                    "id": "call-search-1",
                    "type": "function",
                    "function": {
                        "name": "web_search",
                        "arguments": '{"query":"current wellbeing research"}',
                    },
                }],
            },
            "finish_reason": "tool_calls",
        }]
    }
    final_response = Mock()
    final_response.json.return_value = {
        "choices": [{"message": {"content": "Here is the current information."}}]
    }
    search_response = Mock()
    search_response.json.return_value = {
        "results": [{
            "title": "Research summary",
            "url": "https://example.org/research",
            "content": "A current research summary.",
        }]
    }
    nim_post = Mock(side_effect=[tool_response, final_response])
    search_post = Mock(return_value=search_response)

    def post(url, **kwargs):
        if url.endswith("/chat/completions"):
            return nim_post(url, **kwargs)
        return search_post(url, **kwargs)

    monkeypatch.setattr("inference.services.httpx.post", post)
    service = NvidiaNimTextService(model_id="test-model", api_key="nvidia-test-key")

    result = service.generate_with_web_search("Be helpful.", "What is new?")

    assert result == "Here is the current information."
    assert nim_post.call_count == 2
    first_payload = nim_post.call_args_list[0].kwargs["json"]
    assert first_payload["tools"][0]["function"]["name"] == "web_search"
    follow_up_messages = nim_post.call_args_list[1].kwargs["json"]["messages"]
    assert follow_up_messages[-1] == {
        "role": "tool",
        "tool_call_id": "call-search-1",
        "content": '[{"title": "Research summary", "url": "https://example.org/research", '
        '"content": "A current research summary."}]',
    }
    assert service.last_search_citations == [{
        "name": "Research summary",
        "source_name": "Web search",
        "source_url": "https://example.org/research",
        "verified_at": service._today_hong_kong(),
    }]


def test_nvidia_nim_service_synthesizes_after_search_limit(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-key")

    def tool_call(call_id):
        response = Mock()
        response.json.return_value = {
            "choices": [{
                "message": {
                    "content": None,
                    "tool_calls": [{
                        "id": call_id,
                        "type": "function",
                        "function": {
                            "name": "web_search",
                            "arguments": '{"query":"PolyU current events"}',
                        },
                    }],
                },
                "finish_reason": "tool_calls",
            }]
        }
        return response

    final_response = Mock()
    final_response.json.return_value = {
        "choices": [{"message": {"content": "Here is the event summary."}}]
    }
    nim_post = Mock(side_effect=[
        tool_call("search-1"),
        tool_call("search-2"),
        tool_call("search-3"),
        final_response,
    ])
    search_response = Mock()
    search_response.json.return_value = {
        "results": [{
            "title": "Official events",
            "url": "https://example.org/events",
            "content": "Current university events.",
        }]
    }
    search_post = Mock(return_value=search_response)

    def post(url, **kwargs):
        if url.endswith("/chat/completions"):
            return nim_post(url, **kwargs)
        return search_post(url, **kwargs)

    monkeypatch.setattr("inference.services.httpx.post", post)
    service = NvidiaNimTextService(model_id="test-model", api_key="nvidia-test-key")

    result = service.generate_with_web_search(
        "Use web search.", "Find upcoming events this week."
    )

    assert result == "Here is the event summary."
    assert nim_post.call_count == 4
    assert search_post.call_count == 2
    search_payload = search_post.call_args_list[0].kwargs["json"]
    assert search_payload["include_domains"] == ["polyu.edu.hk"]
    assert f"after {service._today_hong_kong()}" in search_payload["query"]
    capped_tool_messages = nim_post.call_args_list[3].kwargs["json"]["messages"]
    assert "search limit has been reached" in capped_tool_messages[-1]["content"]


def test_nvidia_nim_service_retries_answers_with_past_event_dates(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-key")

    tool_response = Mock()
    tool_response.json.return_value = {
        "choices": [{
            "message": {
                "content": None,
                "tool_calls": [{
                    "id": "event-search",
                    "type": "function",
                    "function": {
                        "name": "web_search",
                        "arguments": '{"query":"PolyU events"}',
                    },
                }],
            },
            "finish_reason": "tool_calls",
        }]
    }
    stale_response = Mock()
    stale_response.json.return_value = {
        "choices": [{"message": {"content": "Events: 2026-10-13 and 2026-10-15."}}]
    }
    corrected_response = Mock()
    corrected_response.json.return_value = {
        "choices": [{"message": {"content": "Upcoming event: 2026-10-15."}}]
    }
    nim_post = Mock(side_effect=[tool_response, stale_response, corrected_response])
    search_response = Mock()
    search_response.json.return_value = {
        "results": [{
            "title": "Official events",
            "url": "https://example.org/events",
            "content": "Events on October 15.",
        }]
    }

    def post(url, **kwargs):
        if url.endswith("/chat/completions"):
            return nim_post(url, **kwargs)
        return search_response

    monkeypatch.setattr("inference.services.httpx.post", post)
    service = NvidiaNimTextService(model_id="test-model", api_key="nvidia-test-key")
    monkeypatch.setattr(
        NvidiaNimTextService,
        "_today_hong_kong",
        staticmethod(lambda: "2026-10-13"),
    )

    result = service.generate_with_web_search(
        "Use current sources.", "Find upcoming PolyU events this week."
    )

    assert result == "Upcoming event: 2026-10-15."
    assert nim_post.call_count == 3
    correction = nim_post.call_args_list[2].kwargs["json"]["messages"][-1]["content"]
    assert "remove every event" in correction


def test_event_date_guard_detects_english_month_names(monkeypatch):
    monkeypatch.setattr(
        NvidiaNimTextService,
        "_today_hong_kong",
        staticmethod(lambda: "2026-10-13"),
    )

    assert NvidiaNimTextService._contains_non_future_event_date("Event on 28 September 2026")
    assert NvidiaNimTextService._contains_non_future_event_date("Event on October 7, 2026")
    assert NvidiaNimTextService._contains_non_future_event_date("Event on 13 Oct 2026")
    assert not NvidiaNimTextService._contains_non_future_event_date("Event on October 15, 2026")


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
    conversation_nim_service = object()
    survey_nim_service = object()
    qwen_factory = Mock()
    nim_factory = Mock(side_effect=[conversation_nim_service, survey_nim_service])
    monkeypatch.setattr("inference.services.Qwen3TextService", qwen_factory)
    monkeypatch.setattr("inference.services.NvidiaNimTextService", nim_factory)

    manager = ModelManager(config_path=str(config_path))

    assert isinstance(manager.text_service(), LazyQwen3TextService)
    assert manager.conversation_text_service() is conversation_nim_service
    assert manager.survey_text_service() is survey_nim_service
    qwen_factory.assert_not_called()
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

    conversation_service = manager.conversation_text_service()
    assert conversation_service is manager.text_service()
    assert isinstance(conversation_service, LazyQwen3TextService)
    qwen_factory.assert_not_called()


def test_model_manager_uses_nim_for_shared_text_provider(tmp_path, monkeypatch):
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        "models:\n"
        "  text:\n"
        "    provider: nvidia_nim\n"
        "    model: nvidia/nemotron-3.5-lightning-30b-a3b\n"
        "    max_new_tokens: 4096\n"
        "    chat_template_kwargs:\n"
        "      enable_thinking: false\n",
        encoding="utf-8",
    )
    nim_service = object()
    nim_factory = Mock(return_value=nim_service)
    monkeypatch.setattr("inference.services.NvidiaNimTextService", nim_factory)
    manager = ModelManager(config_path=str(config_path))

    assert manager.text_service() is nim_service
    nim_factory.assert_called_once_with(
        model_id="nvidia/nemotron-3.5-lightning-30b-a3b",
        generation={"max_new_tokens": 4096},
        base_url=None,
        chat_template_kwargs={"enable_thinking": False},
    )


def test_qwen_agent_does_not_reuse_nim_text_service(tmp_path, monkeypatch):
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        "models:\n"
        "  text:\n"
        "    provider: nvidia_nim\n"
        "    path: ./models/Qwen3-4B-FP8\n"
        "  conversation:\n"
        "    provider: qwen3\n"
        "    path: ./models/Qwen3-4B-FP8\n",
        encoding="utf-8",
    )
    nim_service = object()
    qwen_factory = Mock()
    nim_factory = Mock(return_value=nim_service)
    monkeypatch.setattr("inference.services.Qwen3TextService", qwen_factory)
    monkeypatch.setattr("inference.services.NvidiaNimTextService", nim_factory)
    manager = ModelManager(config_path=str(config_path))

    assert manager.text_service() is nim_service
    assert isinstance(manager.conversation_text_service(), LazyQwen3TextService)
    qwen_factory.assert_not_called()
    nim_factory.assert_called_once()


def test_lazy_qwen_loads_only_on_first_generate(monkeypatch):
    qwen_service = Mock()
    qwen_service.generate.return_value = "Qwen response"
    qwen_factory = Mock(return_value=qwen_service)
    monkeypatch.setattr("inference.services.Qwen3TextService", qwen_factory)

    service = LazyQwen3TextService("./models/Qwen3-4B-FP8")

    qwen_factory.assert_not_called()
    assert service.generate("system", "hello") == "Qwen response"
    assert service.generate("system", "hello again") == "Qwen response"
    qwen_factory.assert_called_once_with("./models/Qwen3-4B-FP8", {})
    assert qwen_service.generate.call_count == 2