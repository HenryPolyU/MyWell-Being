import base64
from pathlib import Path
from unittest.mock import Mock

import httpx
import transformers
from inference.services import (
    LazyMultimodalService,
    ModelManager,
    NvidiaNimMultimodalService,
    QwenOmniService,
)


def test_model_manager_configures_nvidia_nim_multimodal_provider():
    manager = ModelManager()

    service = manager.multimodal_service()

    assert isinstance(service, LazyMultimodalService)
    assert service.provider == "nvidia_nim"
    assert service.settings["model"] == "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"
    assert service.quantization == "8bit"


def test_nvidia_nim_multimodal_sends_audio_and_video_data_urls(tmp_path, monkeypatch):
    video_path = tmp_path / "source.mp4"
    audio_path = tmp_path / "audio.wav"
    prompt_path = tmp_path / "prompt.txt"
    prepared_video_content = b"small prepared mp4"
    video_path.write_bytes(b"source video")
    audio_path.write_bytes(b"RIFF audio bytes")
    prompt_path.write_text("Return an evidence JSON object.", encoding="utf-8")

    monkeypatch.setattr(NvidiaNimMultimodalService, "_video_duration_seconds", lambda _self, _path: 2.0)

    def prepare_video(command, **kwargs):
        assert "120" in command
        assert "fps=2,scale=w='min(1280,iw)':h=-2" in command
        assert "256" in command
        Path(command[-1]).write_bytes(prepared_video_content)
        return Mock(returncode=0)

    monkeypatch.setattr("inference.services.subprocess.run", prepare_video)
    response = Mock()
    response.json.return_value = {
        "choices": [{
            "finish_reason": "stop",
            "message": {"content": '{"evidence":[],"pattern_mapping":{},"audit_flags":[]}'},
        }]
    }
    post = Mock(return_value=response)
    monkeypatch.setattr("inference.services.httpx.post", post)
    service = NvidiaNimMultimodalService(
        model_id="nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        api_key="test-key",
        video_fps=2,
    )

    result = service.analyze(
        str(video_path),
        str(audio_path),
        str(prompt_path),
        {"generation": {"multimodal_max_new_tokens": 4096}},
    )

    assert result["model_response"]["pattern_mapping"] == {}
    request = post.call_args
    assert request.args[0].endswith("/chat/completions")
    assert request.kwargs["headers"]["Authorization"] == "Bearer test-key"
    payload = request.kwargs["json"]
    assert payload["model"] == "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"
    assert payload["max_tokens"] == 4096
    assert payload["chat_template_kwargs"] == {"enable_thinking": False}
    content = payload["messages"][0]["content"]
    assert content[0]["type"] == "video_url"
    assert content[0]["video_url"]["url"] == (
        "data:video/mp4;base64," + base64.b64encode(prepared_video_content).decode("ascii")
    )
    assert content[1]["type"] == "audio_url"
    assert content[1]["audio_url"]["url"].startswith("data:audio/wav;base64,")
    assert content[2] == {"type": "text", "text": "Return an evidence JSON object."}


def test_nvidia_nim_multimodal_supports_audio_only_requests(tmp_path, monkeypatch):
    audio_path = tmp_path / "audio.wav"
    prompt_path = tmp_path / "prompt.txt"
    audio_path.write_bytes(b"RIFF audio bytes")
    prompt_path.write_text("Transcribe speech.", encoding="utf-8")
    response = Mock()
    response.json.return_value = {
        "choices": [{"message": {"content": "Speech transcription."}}]
    }
    post = Mock(return_value=response)
    monkeypatch.setattr("inference.services.httpx.post", post)
    service = NvidiaNimMultimodalService(
        model_id="nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        api_key="test-key",
    )

    result = service.analyze(
        None,
        str(audio_path),
        str(prompt_path),
        {"generation": {"multimodal_max_new_tokens": 2048}},
    )

    assert result["raw_response"] == "Speech transcription."
    content = post.call_args.kwargs["json"]["messages"][0]["content"]
    assert [part["type"] for part in content] == ["audio_url", "text"]
    assert content[0]["audio_url"]["url"].startswith("data:audio/wav;base64,")
    assert post.call_args.kwargs["json"]["max_tokens"] == 2048
    assert post.call_args.kwargs["timeout"] == 180.0


def test_nvidia_nim_audio_only_request_adds_silent_video_placeholder(tmp_path, monkeypatch):
    audio_path = tmp_path / "audio.wav"
    prompt_path = tmp_path / "voice-prompt.txt"
    audio_path.write_bytes(b"RIFF audio bytes")
    prompt_path.write_text("Analyze audio only; ignore black video frames.", encoding="utf-8")
    monkeypatch.setattr(
        NvidiaNimMultimodalService,
        "_audio_duration_seconds",
        staticmethod(lambda _path: 2.0),
    )

    def prepare_black_video(command, **kwargs):
        assert "color=c=black:s=320x240:r=2:d=2.000" in command
        Path(command[-1]).write_bytes(b"black mp4 bytes")
        return Mock(returncode=0)

    monkeypatch.setattr("inference.services.subprocess.run", prepare_black_video)
    response = Mock()
    response.json.return_value = {
        "choices": [{"message": {"content": "{\"evidence\":[],\"pattern_mapping\":[],\"audit_flags\":[]}"}}]
    }
    post = Mock(return_value=response)
    monkeypatch.setattr("inference.services.httpx.post", post)
    service = NvidiaNimMultimodalService(
        model_id="nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        api_key="test-key",
        video_fps=2,
        max_video_frames=256,
    )

    result = service.analyze(None, str(audio_path), str(prompt_path), {})

    assert "model_response" in result
    content = post.call_args.kwargs["json"]["messages"][0]["content"]
    assert [part["type"] for part in content] == ["video_url", "audio_url", "text"]
    assert content[0]["video_url"]["url"].startswith("data:video/mp4;base64,")
    assert "ignore black video frames" in content[2]["text"]


def test_nvidia_nim_multimodal_retries_transient_server_errors(tmp_path, monkeypatch):
    audio_path = tmp_path / "audio.wav"
    prompt_path = tmp_path / "prompt.txt"
    audio_path.write_bytes(b"RIFF audio bytes")
    prompt_path.write_text("Transcribe speech.", encoding="utf-8")

    unavailable = httpx.Response(
        503,
        request=httpx.Request("POST", "https://example.test/chat/completions"),
    )
    recovered = Mock()
    recovered.json.return_value = {
        "choices": [{"message": {"content": "Speech transcription."}}]
    }
    post = Mock(side_effect=[unavailable, recovered])
    monkeypatch.setattr("inference.services.httpx.post", post)
    monkeypatch.setattr("inference.services.time.sleep", lambda _delay: None)
    service = NvidiaNimMultimodalService(
        model_id="nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        api_key="test-key",
    )

    result = service.analyze(None, str(audio_path), str(prompt_path), {})

    assert result["raw_response"] == "Speech transcription."
    assert post.call_count == 2


def test_lazy_multimodal_service_can_keep_qwen_omni_provider():
    service = LazyMultimodalService("qwen_omni", "models/Qwen2.5-Omni-3B", "8bit")

    assert service.provider == "qwen_omni"


def test_qwen_omni_passes_8bit_quantization_to_transformers(monkeypatch):
    model = Mock()
    processor = Mock()
    quantization_config = object()
    model_loader = Mock(return_value=model)
    processor_loader = Mock(return_value=processor)
    quantization_config_factory = Mock(return_value=quantization_config)
    model_type = transformers.Qwen2_5OmniForConditionalGeneration
    processor_type = transformers.Qwen2_5OmniProcessor

    monkeypatch.setattr(model_type, "from_pretrained", model_loader)
    monkeypatch.setattr(processor_type, "from_pretrained", processor_loader)
    monkeypatch.setattr("inference.services.BitsAndBytesConfig", quantization_config_factory)
    monkeypatch.setattr("inference.services.torch.cuda.is_available", lambda: True)
    monkeypatch.setattr("inference.services.torch.cuda.current_device", lambda: 0)

    QwenOmniService("models/Qwen2.5-Omni-3B", quantization="8bit")

    quantization_config_factory.assert_called_once_with(
        load_in_8bit=True,
        llm_int8_enable_fp32_cpu_offload=True,
    )
    assert model_loader.call_args.kwargs["quantization_config"] is quantization_config
    assert model_loader.call_args.kwargs["device_map"] == {
        "thinker": 0,
        "talker": 0,
        "token2wav": "cpu",
    }