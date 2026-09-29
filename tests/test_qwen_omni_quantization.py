from unittest.mock import Mock

import transformers

from inference.services import LazyMultimodalService, ModelManager, QwenOmniService


def test_model_manager_configures_qwen_omni_for_8bit():
    manager = ModelManager()

    service = manager.multimodal_service()

    assert isinstance(service, LazyMultimodalService)
    assert service.quantization == "8bit"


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