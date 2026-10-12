from __future__ import annotations

import gc
import json
import os
from pathlib import Path
from typing import Any, Sequence

import httpx
import torch
from dotenv import load_dotenv
from transformers import AutoModel, AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

from .media import ensure_frame_count, load_audio, load_frames, resize_frames
from .model_contracts import MultimodalService, TextGenerationService


class Qwen3TextService(TextGenerationService):
    def __init__(self, model_path: str, generation: dict[str, int] | None = None):
        self.model_path = model_path
        self.generation = generation or {}
        self.tokenizer = AutoTokenizer.from_pretrained(
            model_path,
            trust_remote_code=True,
            use_fast=True,
        )
        self.model = AutoModelForCausalLM.from_pretrained(
            model_path,
            trust_remote_code=True,
            device_map="auto" if torch.cuda.is_available() else None,
            attn_implementation="sdpa",
            use_cache=True,
        )
        self._supports_chat_api = callable(getattr(self.model, "chat", None))

    def _input_device(self):
        device = getattr(self.model, "device", None)
        if isinstance(device, torch.device) and device.type != "cpu":
            return device
        try:
            return next(self.model.parameters()).device
        except StopIteration:
            return device

    def generate(
        self,
        system_prompt: str,
        user_input: str,
        history: Sequence[tuple[str, str]] | None = None,
        max_new_tokens: int | None = None,
        do_sample: bool = True,
        temperature: float = 0.7,
    ) -> str:
        if max_new_tokens is None:
            max_new_tokens = self.generation.get("conversation_max_new_tokens", 128)
        messages = [{"role": "system", "content": system_prompt}]
        for old_user, old_reply in history or ():
            messages.extend([
                {"role": "user", "content": old_user},
                {"role": "assistant", "content": old_reply},
            ])
        messages.append({"role": "user", "content": user_input})

        if self._supports_chat_api:
            kwargs: dict[str, Any] = {
                "image": None,
                "msgs": messages,
                "tokenizer": self.tokenizer,
                "omni_mode": False,
                "enable_thinking": False,
                "do_sample": do_sample,
                "num_beams": 1,
                "max_new_tokens": max_new_tokens,
            }
            if do_sample:
                kwargs["temperature"] = max(temperature, 1e-5)
            try:
                result = self.model.chat(**kwargs)
            except TypeError:
                result = self.model.chat(
                    msgs=messages,
                    tokenizer=self.tokenizer,
                    max_new_tokens=max_new_tokens,
                )
            if isinstance(result, tuple):
                result = result[0]
            return str(result).strip()

        prompt = self.tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        inputs = self.tokenizer(prompt, return_tensors="pt")
        device = self._input_device()
        if device is not None:
            inputs = {key: value.to(device) for key, value in inputs.items()}
        kwargs = {
            "input_ids": inputs["input_ids"],
            "max_new_tokens": max_new_tokens,
            "do_sample": do_sample,
            "num_beams": 1,
            "repetition_penalty": 1.05,
        }
        if do_sample:
            kwargs.update({"temperature": max(temperature, 1e-5), "top_p": 0.95})
        if "attention_mask" in inputs:
            kwargs["attention_mask"] = inputs["attention_mask"]
        if self.tokenizer.eos_token_id is not None:
            kwargs["eos_token_id"] = self.tokenizer.eos_token_id
        kwargs["pad_token_id"] = self.tokenizer.eos_token_id or self.tokenizer.pad_token_id
        output_ids = self.model.generate(**kwargs)
        response_ids = output_ids[0][inputs["input_ids"].shape[-1] :]
        return self.tokenizer.decode(response_ids, skip_special_tokens=True).strip()

    def close(self) -> None:
        del self.model
        del self.tokenizer
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


class NvidiaNimTextService(TextGenerationService):
    def __init__(
        self,
        model_id: str,
        generation: dict[str, int] | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        chat_template_kwargs: dict[str, Any] | None = None,
    ):
        project_root = Path(__file__).resolve().parents[1]
        load_dotenv(project_root / ".env")
        self.api_key = api_key or os.environ.get("NVIDIA_API_KEY", "").strip()
        if not self.api_key:
            raise RuntimeError("NVIDIA_API_KEY is required for the NVIDIA NIM provider")
        self.model_id = model_id
        self.generation = generation or {}
        self.chat_template_kwargs = chat_template_kwargs or {}
        self.base_url = (
            base_url
            or os.environ.get("NVIDIA_NIM_BASE_URL")
            or "https://integrate.api.nvidia.com/v1"
        ).rstrip("/")

    def generate(
        self,
        system_prompt: str,
        user_input: str,
        history: Sequence[tuple[str, str]] | None = None,
        max_new_tokens: int | None = None,
        do_sample: bool = True,
        temperature: float = 0.7,
    ) -> str:
        messages = [{"role": "system", "content": system_prompt}]
        for old_user, old_reply in history or ():
            messages.extend([
                {"role": "user", "content": old_user},
                {"role": "assistant", "content": old_reply},
            ])
        messages.append({"role": "user", "content": user_input})

        payload: dict[str, Any] = {
            "model": self.model_id,
            "messages": messages,
            "max_tokens": max_new_tokens or self.generation.get(
                "max_new_tokens", self.generation.get("conversation_max_new_tokens", 1024)
            ),
            "stream": False,
        }
        if do_sample:
            payload["temperature"] = max(temperature, 1e-5)
        if self.chat_template_kwargs:
            payload["chat_template_kwargs"] = self.chat_template_kwargs

        try:
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
                timeout=90.0,
            )
            response.raise_for_status()
            result = response.json()
        except httpx.HTTPStatusError as error:
            raise RuntimeError(
                f"NVIDIA NIM chat completion failed (HTTP {error.response.status_code})"
            ) from None
        except (httpx.RequestError, ValueError) as error:
            raise RuntimeError(
                f"NVIDIA NIM chat completion failed ({type(error).__name__})"
            ) from None

        choices = result.get("choices", []) if isinstance(result, dict) else []
        if not choices or not isinstance(choices[0], dict):
            raise RuntimeError("NVIDIA NIM returned no chat completion choices")
        choice = choices[0]
        message = choice.get("message", {})
        content = message.get("content", "") if isinstance(message, dict) else ""
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError(
                "NVIDIA NIM returned no final assistant text "
                f"(finish_reason={choice.get('finish_reason', 'unknown')})"
            )
        return content.strip()


class QwenOmniService(MultimodalService):
    def __init__(self, model_path: str, quantization: str = "none"):
        from transformers import Qwen2_5OmniForConditionalGeneration

        quantization = quantization.strip().lower()
        if quantization not in {"none", "8bit"}:
            raise ValueError(f"Unsupported Qwen Omni quantization: {quantization}")
        if quantization == "8bit" and not torch.cuda.is_available():
            raise RuntimeError("Qwen Omni 8-bit quantization requires a CUDA GPU")

        model_kwargs: dict[str, Any] = {
            "local_files_only": True,
            "torch_dtype": torch.bfloat16 if torch.cuda.is_available() else torch.float32,
            "device_map": "auto",
            "low_cpu_mem_usage": True,
        }
        if quantization == "8bit":
            gpu_device = torch.cuda.current_device()
            model_kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_8bit=True,
                llm_int8_enable_fp32_cpu_offload=True,
            )
            model_kwargs["device_map"] = {
                "thinker": gpu_device,
                "talker": gpu_device,
                "token2wav": "cpu",
            }

        self.model = Qwen2_5OmniForConditionalGeneration.from_pretrained(
            model_path,
            **model_kwargs,
        )
        self.model.eval()
        self.processor = __import__("transformers").Qwen2_5OmniProcessor.from_pretrained(
            model_path,
            local_files_only=True,
        )

    def analyze(self, video_path: str | None, audio_path: str, prompt_path: str, config: dict[str, Any]) -> dict[str, Any]:
        from qwen_omni_utils import process_mm_info

        prompt = Path(prompt_path).read_text(encoding="utf-8").strip()
        audio, _, _ = load_audio(audio_path, sr=16000, max_duration=config.get("max_duration"))
        content = []
        if video_path:
            content.append({"type": "video", "video": video_path})
        content.extend([
            {"type": "audio", "audio": audio},
            {"type": "text", "text": prompt},
        ])
        conversation = [{"role": "user", "content": content}]
        text = self.processor.apply_chat_template(conversation, add_generation_prompt=True, tokenize=False)
        audios, images, videos = process_mm_info(conversation, use_audio_in_video=False)
        inputs = self.processor(
            text=text,
            audio=audios,
            images=images,
            videos=videos,
            return_tensors="pt",
            padding=True,
            use_audio_in_video=False,
        )
        device = next(self.model.parameters()).device
        inputs = {key: value.to(device) if hasattr(value, "to") else value for key, value in inputs.items()}
        with torch.no_grad():
            output_ids = self.model.generate(
                **inputs,
                return_audio=False,
                max_new_tokens=config.get("generation", {}).get(
                    "multimodal_max_new_tokens", 1024
                ),
            )
        if isinstance(output_ids, tuple):
            output_ids = output_ids[0]
        decoded = self.processor.batch_decode(output_ids, skip_special_tokens=True, clean_up_tokenization_spaces=False)
        raw_response = decoded[0] if decoded else ""
        result: dict[str, Any] = {"raw_response": raw_response}
        first_brace = raw_response.find("{")
        last_brace = raw_response.rfind("}")
        if first_brace >= 0 and last_brace > first_brace:
            try:
                parsed = json.loads(raw_response[first_brace : last_brace + 1])
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, dict):
                result["model_response"] = parsed
        return result

    def close(self) -> None:
        del self.model
        del self.processor
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


class MiniCPMService(MultimodalService):
    def __init__(self, model_path: str):
        self.model_path = model_path
        self.tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True)
        self.model = AutoModel.from_pretrained(
            model_path,
            trust_remote_code=True,
            attn_implementation="sdpa",
            torch_dtype=torch.bfloat16 if torch.cuda.is_available() else torch.float32,
            device_map="auto",
            init_vision=True,
            init_audio=True,
            init_tts=False,
        )
        self.model.eval()

    def analyze(self, video_path: str, audio_path: str, prompt_path: str, config: dict[str, Any]) -> dict[str, Any]:
        audio, sr, audio_duration = load_audio(
            audio_path,
            sr=16000,
            max_duration=config.get("max_duration"),
        )
        frames, _, _, video_duration = load_frames(
            video_path,
            max_frames=config.get("max_frames", 60),
            max_duration=audio_duration,
        )
        if video_duration < audio_duration:
            audio = audio[: int(video_duration * sr)]
            audio_duration = video_duration

        frames = resize_frames(frames, max_width=800, max_height=800)
        frames = ensure_frame_count(frames, min(len(frames), config.get("max_frames", 60)))
        prompt = Path(prompt_path).read_text(encoding="utf-8")
        messages = [{"role": "user", "content": frames + [audio, prompt]}]
        chat_kwargs: dict[str, Any] = {
            "sampling": True,
            "temperature": 0.7,
            "max_new_tokens": config.get("generation", {}).get(
                "multimodal_max_new_tokens", 1024
            ),
            "use_image_id": False,
            "max_slice_nums": 1,
        }
        with torch.no_grad():
            response = self.model.chat(
                msgs=messages,
                tokenizer=self.tokenizer,
                **chat_kwargs,
            )
        if isinstance(response, tuple):
            response = response[0]
        result: dict[str, Any] = {"model_response": response}
        if isinstance(response, str):
            try:
                result["model_response"] = json.loads(response)
            except json.JSONDecodeError:
                result["raw_response"] = response
        return result

    def close(self) -> None:
        del self.model
        del self.tokenizer
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


class LazyMultimodalService(MultimodalService):
    def __init__(self, provider: str, model_path: str, quantization: str = "none"):
        self.provider = provider
        self.model_path = model_path
        self.quantization = quantization
        self._service: MultimodalService | None = None

    def _get_service(self) -> MultimodalService:
        if self._service is None:
            if self.provider == "qwen_omni":
                self._service = QwenOmniService(self.model_path, self.quantization)
            elif self.provider == "minicpm":
                self._service = MiniCPMService(self.model_path)
            else:
                raise ValueError(f"Unsupported multimodal provider: {self.provider}")
        return self._service

    def analyze(self, video_path: str, audio_path: str, prompt_path: str, config: dict[str, Any]) -> dict[str, Any]:
        return self._get_service().analyze(video_path, audio_path, prompt_path, config)

    def close(self) -> None:
        if self._service is not None and hasattr(self._service, "close"):
            self._service.close()
        self._service = None


class ModelManager:
    def __init__(self, config_path: str | None = None):
        path = Path(config_path or Path(__file__).resolve().parents[1] / "config" / "config.yaml")
        import yaml
        self.config = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        self._text_service: TextGenerationService | None = None
        self._role_text_services: dict[str, TextGenerationService] = {}
        self._multimodal_service: MultimodalService | None = None

    def text_service(self) -> TextGenerationService:
        if self._text_service is None:
            settings = self.config.get("models", {}).get("text", {})
            self._text_service = Qwen3TextService(
                settings.get("path", "./models/Qwen3-4B-FP8"),
                self.config.get("generation", {}),
            )
        return self._text_service

    def _configured_text_service(self, role: str) -> TextGenerationService:
        if role in self._role_text_services:
            return self._role_text_services[role]

        settings = self.config.get("models", {}).get(role, {})
        provider = str(settings.get("provider", "qwen3")).strip().lower()
        if provider == "nvidia_nim":
            service = NvidiaNimTextService(
                model_id=settings.get("model", "nvidia/nemotron-3.5-lightning-30b-a3b"),
                generation={"max_new_tokens": settings.get("max_new_tokens", 1024)},
                base_url=settings.get("base_url"),
                chat_template_kwargs=settings.get("chat_template_kwargs"),
            )
        elif provider == "qwen3":
            text_settings = self.config.get("models", {}).get("text", {})
            default_path = text_settings.get("path", "./models/Qwen3-4B-FP8")
            path = settings.get("path", default_path)
            if path == default_path:
                service = self.text_service()
            else:
                service = Qwen3TextService(
                path,
                self.config.get("generation", {}),
            )
        else:
            raise ValueError(f"Unsupported {role} text provider: {provider}")

        self._role_text_services[role] = service
        return service

    def conversation_text_service(self) -> TextGenerationService:
        return self._configured_text_service("conversation")

    def survey_text_service(self) -> TextGenerationService:
        return self._configured_text_service("survey")

    def multimodal_service(self) -> MultimodalService:
        if self._multimodal_service is None:
            settings = self.config.get("models", {}).get("multimodal", {})
            provider = settings.get("provider", "qwen_omni").lower()
            path = settings.get("path", self.config.get("model_path"))
            self._multimodal_service = LazyMultimodalService(
                provider,
                path,
                settings.get("quantization", "none"),
            )
        return self._multimodal_service

    def close(self) -> None:
        closed_ids: set[int] = set()
        for service in (
            *self._role_text_services.values(),
            self._text_service,
            self._multimodal_service,
        ):
            if service is not None and id(service) in closed_ids:
                continue
            if service is not None and hasattr(service, "close"):
                service.close()
                closed_ids.add(id(service))
        self._role_text_services.clear()
        self._text_service = None
        self._multimodal_service = None
