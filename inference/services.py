from __future__ import annotations

import base64
import gc
import json
import logging
import math
import os
import re
import subprocess
import tempfile
import time
import wave
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from threading import Lock, local
from typing import Any, Iterator, Sequence
from zoneinfo import ZoneInfo

import httpx
import torch
from dotenv import load_dotenv
from transformers import AutoModel, AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

from .media import ensure_frame_count, load_audio, load_frames, resize_frames
from .model_contracts import MultimodalService, TextGenerationService


logger = logging.getLogger(__name__)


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


class LazyQwen3TextService(TextGenerationService):
    def __init__(self, model_path: str, generation: dict[str, int] | None = None):
        self.model_path = model_path
        self.generation = generation or {}
        self._service: Qwen3TextService | None = None
        self._service_lock = Lock()
        self._generation_lock = Lock()

    def _get_service(self) -> Qwen3TextService:
        if self._service is None:
            with self._service_lock:
                if self._service is None:
                    self._service = Qwen3TextService(self.model_path, self.generation)
        return self._service

    def generate(
        self,
        system_prompt: str,
        user_input: str,
        history: Sequence[tuple[str, str]] | None = None,
        max_new_tokens: int | None = None,
        do_sample: bool = True,
        temperature: float = 0.7,
    ) -> str:
        with self._generation_lock:
            return self._get_service().generate(
                system_prompt=system_prompt,
                user_input=user_input,
                history=history,
                max_new_tokens=max_new_tokens,
                do_sample=do_sample,
                temperature=temperature,
            )

    def close(self) -> None:
        with self._service_lock:
            if self._service is not None:
                self._service.close()
                self._service = None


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
        self.tavily_api_key = os.environ.get("TAVILY_API_KEY", "").strip()
        self._search_state = local()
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

    @property
    def last_search_citations(self) -> list[dict[str, str]]:
        citations = getattr(self._search_state, "citations", None)
        if citations is None:
            citations = []
            self._search_state.citations = citations
        return citations

    @last_search_citations.setter
    def last_search_citations(self, citations: list[dict[str, str]]) -> None:
        self._search_state.citations = citations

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

        choice = self._request_chat_completion(payload)
        message = choice.get("message", {})
        content = message.get("content", "") if isinstance(message, dict) else ""
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError(
                "NVIDIA NIM returned no final assistant text "
                f"(finish_reason={choice.get('finish_reason', 'unknown')})"
            )
        return content.strip()

    def generate_with_web_search(
        self,
        system_prompt: str,
        user_input: str,
        history: Sequence[tuple[str, str]] | None = None,
        max_new_tokens: int | None = None,
        do_sample: bool = True,
        temperature: float = 0.7,
    ) -> str:
        self.last_search_citations = []
        if not self.tavily_api_key:
            return self.generate(
                system_prompt, user_input, history, max_new_tokens, do_sample, temperature
            )

        messages = [{"role": "system", "content": system_prompt}]
        for old_user, old_reply in history or ():
            messages.extend([
                {"role": "user", "content": old_user},
                {"role": "assistant", "content": old_reply},
            ])
        messages.append({"role": "user", "content": user_input})
        tools = [{
            "type": "function",
            "function": {
                "name": "web_search",
                "description": "Search the public web for current or factual information.",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                    "additionalProperties": False,
                },
            },
        }]
        max_tokens = max_new_tokens or self.generation.get(
            "max_new_tokens", self.generation.get("conversation_max_new_tokens", 1024)
        )
        search_count = 0
        current_event_request = self._is_current_event_request(user_input)
        freshness_retry_used = False
        for _tool_round in range(5):
            payload: dict[str, Any] = {
                "model": self.model_id,
                "messages": messages,
                "max_tokens": max_tokens,
                "stream": False,
            }
            if do_sample:
                payload["temperature"] = max(temperature, 1e-5)
            if self.chat_template_kwargs:
                payload["chat_template_kwargs"] = self.chat_template_kwargs
            if search_count < 2:
                payload["tools"] = tools
                payload["tool_choice"] = "auto"

            choice = self._request_chat_completion(payload)
            message = choice.get("message", {})
            if not isinstance(message, dict):
                raise RuntimeError("NVIDIA NIM returned an invalid assistant message")
            tool_calls = message.get("tool_calls")
            if not isinstance(tool_calls, list) or not tool_calls:
                content = message.get("content", "")
                if isinstance(content, str) and content.strip():
                    if current_event_request and self._contains_non_future_event_date(content):
                        if not freshness_retry_used:
                            today = self._today_hong_kong()
                            messages.extend([
                                {"role": "assistant", "content": content.strip()},
                                {
                                    "role": "user",
                                    "content": (
                                        f"Today's date is {today}. Rewrite your answer and remove "
                                        "every event dated today or earlier. Do not "
                                        "mention expired events even as exclusions. Include only "
                                        "events after today explicitly supported by the search "
                                        "results; if none remain, say no upcoming events could be verified."
                                    ),
                                },
                            ])
                            freshness_retry_used = True
                            continue
                        return (
                            f"I couldn't verify upcoming PolyU events after "
                            f"{self._today_hong_kong()}. Please review the official sources below."
                        )
                    return content.strip()
                raise RuntimeError(
                    "NVIDIA NIM returned no final assistant text "
                    f"(finish_reason={choice.get('finish_reason', 'unknown')})"
                )
            messages.append({
                "role": "assistant",
                "content": message.get("content"),
                "tool_calls": tool_calls,
            })
            processed_tool_call = False
            for tool_call in tool_calls:
                if not isinstance(tool_call, dict):
                    continue
                call_id = tool_call.get("id")
                if not isinstance(call_id, str):
                    continue
                processed_tool_call = True
                function = tool_call.get("function", {})
                result: list[dict[str, str]]
                if not isinstance(function, dict) or function.get("name") != "web_search":
                    result = [{"error": "Unsupported tool."}]
                elif search_count >= 2:
                    result = [{"message": "The per-turn web search limit has been reached."}]
                else:
                    try:
                        arguments = json.loads(function.get("arguments", "{}"))
                    except (TypeError, json.JSONDecodeError):
                        arguments = {}
                    query = arguments.get("query") if isinstance(arguments, dict) else None
                    if not isinstance(query, str) or not query.strip():
                        result = [{"error": "A non-empty query is required."}]
                    else:
                        result = self._search_web(
                            query.strip(),
                            current_events=self._is_current_event_request(user_input),
                        )
                        search_count += 1
                messages.append({
                    "role": "tool",
                    "tool_call_id": call_id,
                    "content": json.dumps(result, ensure_ascii=False),
                })
            if not processed_tool_call:
                content = message.get("content", "")
                if isinstance(content, str) and content.strip():
                    return content.strip()
                return "I couldn't complete the web search for that question."
        if self.last_search_citations:
            return "I found web sources but couldn't produce a reliable summary. Please review the cited pages."
        return "I couldn't complete the web search for that question."

    @staticmethod
    def _today_hong_kong() -> str:
        return datetime.now(ZoneInfo("Asia/Hong_Kong")).date().isoformat()

    @staticmethod
    def _is_current_event_request(user_input: str) -> bool:
        normalized = user_input.casefold()
        asks_about_events = any(term in normalized for term in ("活動", "event", "events"))
        asks_for_recent_information = any(
            term in normalized
            for term in ("this week", "本週", "這週", "近期", "最新", "upcoming", "today", "今天")
        )
        return asks_about_events and asks_for_recent_information

    @classmethod
    def _contains_non_future_event_date(cls, content: str) -> bool:
        today = datetime.strptime(cls._today_hong_kong(), "%Y-%m-%d").date()
        date_pattern = re.compile(
            r"(?<!\d)(20\d{2})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})日?"
        )
        for match in date_pattern.finditer(content):
            try:
                event_date = datetime(*(int(part) for part in match.groups())).date()
            except ValueError:
                continue
            if event_date <= today:
                return True

        month_name = (
            r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
            r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|"
            r"Nov(?:ember)?|Dec(?:ember)?"
        )
        day_month_year = re.compile(
            rf"\b(\d{{1,2}})\s+({month_name})\s+(20\d{{2}})\b", re.IGNORECASE
        )
        month_day_year = re.compile(
            rf"\b({month_name})\s+(\d{{1,2}}),?\s+(20\d{{2}})\b", re.IGNORECASE
        )
        for pattern, day_group, month_group, year_group in (
            (day_month_year, 1, 2, 3),
            (month_day_year, 2, 1, 3),
        ):
            for match in pattern.finditer(content):
                try:
                    month = datetime.strptime(match.group(month_group)[:3], "%b").month
                    event_date = datetime(
                        int(match.group(year_group)),
                        month,
                        int(match.group(day_group)),
                    ).date()
                except ValueError:
                    continue
                if event_date <= today:
                    return True
        return False

    def _search_web(self, query: str, current_events: bool = False) -> list[dict[str, str]]:
        search_payload: dict[str, Any] = {
            "api_key": self.tavily_api_key,
            "query": query,
            "max_results": 5,
            "search_depth": "basic",
            "include_answer": False,
        }
        if current_events:
            today = self._today_hong_kong()
            search_payload["query"] = f"{query} upcoming PolyU events after {today}"
            search_payload["include_domains"] = ["polyu.edu.hk"]
        try:
            response = httpx.post(
                "https://api.tavily.com/search",
                json=search_payload,
                timeout=15.0,
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as error:
            return [{"error": f"Web search failed ({type(error).__name__})."}]

        results = payload.get("results", []) if isinstance(payload, dict) else []
        formatted: list[dict[str, str]] = []
        for item in results[:5] if isinstance(results, list) else []:
            if not isinstance(item, dict):
                continue
            title = item.get("title")
            url = item.get("url")
            content = item.get("content")
            if not all(isinstance(value, str) and value.strip() for value in (title, url, content)):
                continue
            formatted.append({"title": title.strip(), "url": url.strip(), "content": content.strip()})
            if url.startswith(("https://", "http://")) and not any(
                citation["source_url"] == url for citation in self.last_search_citations
            ):
                self.last_search_citations.append({
                    "name": title.strip(),
                    "source_name": "Web search",
                    "source_url": url.strip(),
                    "verified_at": self._today_hong_kong(),
                })
        return formatted or [{"message": "No useful search results were found."}]

    def _request_chat_completion(self, payload: dict[str, Any]) -> dict[str, Any]:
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
        return choices[0]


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


class NvidiaNimMultimodalService(MultimodalService):
    _MAX_REQUEST_ATTEMPTS = 3
    _RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

    def __init__(
        self,
        model_id: str,
        base_url: str | None = None,
        api_key: str | None = None,
        max_new_tokens: int = 4096,
        max_video_duration_seconds: int = 120,
        video_fps: int = 2,
        max_video_frames: int = 256,
        chat_template_kwargs: dict[str, Any] | None = None,
    ):
        project_root = Path(__file__).resolve().parents[1]
        load_dotenv(project_root / ".env")
        self.api_key = api_key or os.environ.get("NVIDIA_API_KEY", "").strip()
        if not self.api_key:
            raise RuntimeError("NVIDIA_API_KEY is required for the NVIDIA NIM provider")
        self.model_id = model_id
        self.base_url = (
            base_url
            or os.environ.get("NVIDIA_NIM_BASE_URL")
            or "https://integrate.api.nvidia.com/v1"
        ).rstrip("/")
        self.max_new_tokens = max_new_tokens
        self.max_video_duration_seconds = max_video_duration_seconds
        self.video_fps = video_fps
        self.max_video_frames = max_video_frames
        self.chat_template_kwargs = chat_template_kwargs or {"enable_thinking": False}

    @staticmethod
    def _video_duration_seconds(video_path: str) -> float:
        import cv2

        capture = cv2.VideoCapture(video_path)
        try:
            fps = capture.get(cv2.CAP_PROP_FPS)
            frame_count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
            return frame_count / fps if fps > 0 and frame_count > 0 else 0.0
        finally:
            capture.release()

    @staticmethod
    def _audio_duration_seconds(audio_path: str) -> float | None:
        try:
            with wave.open(audio_path, "rb") as audio_file:
                sample_rate = audio_file.getframerate()
                if sample_rate <= 0:
                    return None
                return audio_file.getnframes() / sample_rate
        except (EOFError, OSError, wave.Error):
            return None

    @contextmanager
    def _prepared_video(
        self,
        video_path: str | None,
        audio_path: str | None = None,
    ) -> Iterator[Path | None]:
        if not video_path:
            duration = self._audio_duration_seconds(audio_path) if audio_path else None
            if duration is None or duration <= 0:
                yield None
                return

            duration = min(
                duration,
                self.max_video_duration_seconds,
                self.max_video_frames / self.video_fps,
            )
            frame_count = max(1, min(self.max_video_frames, math.ceil(duration * self.video_fps)))
            with tempfile.TemporaryDirectory(prefix="mywellbeing-nim-audio-placeholder-") as temp_dir:
                prepared_path = Path(temp_dir) / "audio-placeholder.mp4"
                command = [
                    "ffmpeg",
                    "-nostdin",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color=c=black:s=320x240:r={self.video_fps}:d={duration:.3f}",
                    "-frames:v",
                    str(frame_count),
                    "-an",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "ultrafast",
                    "-crf",
                    "28",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(prepared_path),
                ]
                try:
                    result = subprocess.run(
                        command,
                        capture_output=True,
                        text=True,
                        timeout=60,
                        check=False,
                    )
                except subprocess.TimeoutExpired as error:
                    raise RuntimeError("NVIDIA NIM black video preparation timed out") from error
                if result.returncode != 0 or not prepared_path.is_file() or not prepared_path.stat().st_size:
                    raise RuntimeError("Unable to prepare black video for audio-only NIM request")
                yield prepared_path
            return

        duration = self._video_duration_seconds(video_path)
        if duration and duration < 1 / self.video_fps:
            yield Path(video_path)
            return

        with tempfile.TemporaryDirectory(prefix="mywellbeing-nim-video-") as temp_dir:
            prepared_path = Path(temp_dir) / "recording.mp4"
            command = [
                "ffmpeg",
                "-nostdin",
                "-y",
                "-i",
                video_path,
                "-t",
                str(self.max_video_duration_seconds),
                "-vf",
                f"fps={self.video_fps},scale=w='min(1280,iw)':h=-2",
                "-frames:v",
                str(self.max_video_frames),
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-crf",
                "28",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(prepared_path),
            ]
            try:
                result = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    timeout=180,
                    check=False,
                )
            except subprocess.TimeoutExpired as error:
                raise RuntimeError("NVIDIA NIM video preparation timed out") from error
            if result.returncode != 0 or not prepared_path.is_file() or not prepared_path.stat().st_size:
                raise RuntimeError("Unable to prepare video for NVIDIA NIM")
            yield prepared_path

    @staticmethod
    def _data_url(path: Path, mime_type: str) -> str:
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        return f"data:{mime_type};base64,{encoded}"

    def analyze(
        self,
        video_path: str | None,
        audio_path: str,
        prompt_path: str,
        config: dict[str, Any],
    ) -> dict[str, Any]:
        prompt = Path(prompt_path).read_text(encoding="utf-8").strip()
        audio_url = self._data_url(Path(audio_path), "audio/wav")
        generation = config.get("generation", {})
        max_tokens = min(
            self.max_new_tokens,
            generation.get("multimodal_max_new_tokens", self.max_new_tokens),
        )

        with self._prepared_video(video_path, audio_path) as prepared_video:
            video_size_bytes = prepared_video.stat().st_size if prepared_video is not None else 0
            audio_size_bytes = Path(audio_path).stat().st_size
            content: list[dict[str, Any]] = []
            if prepared_video is not None:
                content.append({
                    "type": "video_url",
                    "video_url": {"url": self._data_url(prepared_video, "video/mp4")},
                })
            content.extend([
                {"type": "audio_url", "audio_url": {"url": audio_url}},
                {"type": "text", "text": prompt},
            ])
            payload = {
                "model": self.model_id,
                "messages": [{"role": "user", "content": content}],
                "max_tokens": max_tokens,
                "temperature": 0.2,
                "top_k": 1,
                "chat_template_kwargs": self.chat_template_kwargs,
                "mm_processor_kwargs": {"use_audio_in_video": False},
                "stream": False,
            }
            logger.info(
                "NIM multimodal request input video_bytes=%d audio_bytes=%d video_url_chars=%d audio_url_chars=%d",
                video_size_bytes,
                audio_size_bytes,
                len(content[0]["video_url"]["url"]) if prepared_video is not None else 0,
                len(audio_url),
            )
            for attempt in range(self._MAX_REQUEST_ATTEMPTS):
                try:
                    response = httpx.post(
                        f"{self.base_url}/chat/completions",
                        headers={"Authorization": f"Bearer {self.api_key}"},
                        json=payload,
                        timeout=180.0,
                    )
                    response.raise_for_status()
                    result = response.json()
                    break
                except httpx.HTTPStatusError as error:
                    status_code = error.response.status_code
                    logger.warning(
                        "NIM multimodal request returned HTTP %d on attempt %d/%d",
                        status_code,
                        attempt + 1,
                        self._MAX_REQUEST_ATTEMPTS,
                    )
                    if (
                        status_code not in self._RETRYABLE_STATUS_CODES
                        or attempt + 1 == self._MAX_REQUEST_ATTEMPTS
                    ):
                        raise RuntimeError(
                            "NVIDIA NIM multimodal request failed "
                            f"(HTTP {status_code})"
                        ) from None
                except httpx.RequestError as error:
                    if attempt + 1 == self._MAX_REQUEST_ATTEMPTS:
                        raise RuntimeError(
                            f"NVIDIA NIM multimodal request failed ({type(error).__name__})"
                        ) from None
                except ValueError as error:
                    raise RuntimeError(
                        f"NVIDIA NIM multimodal request failed ({type(error).__name__})"
                    ) from None

                time.sleep(0.5 * (2**attempt))
            else:
                raise RuntimeError("NVIDIA NIM multimodal request failed after retries")

        choices = result.get("choices", []) if isinstance(result, dict) else []
        if not choices or not isinstance(choices[0], dict):
            raise RuntimeError("NVIDIA NIM returned no multimodal completion choices")
        choice = choices[0]
        message = choice.get("message", {})
        raw_response = message.get("content", "") if isinstance(message, dict) else ""
        if not isinstance(raw_response, str) or not raw_response.strip():
            raise RuntimeError(
                "NVIDIA NIM returned no final multimodal text "
                f"(finish_reason={choice.get('finish_reason', 'unknown')})"
            )

        output: dict[str, Any] = {"raw_response": raw_response.strip()}
        first_brace = raw_response.find("{")
        last_brace = raw_response.rfind("}")
        if first_brace >= 0 and last_brace > first_brace:
            try:
                parsed = json.loads(raw_response[first_brace:last_brace + 1])
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, dict):
                output["model_response"] = parsed
        return output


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
    def __init__(
        self,
        provider: str,
        model_path: str,
        quantization: str = "none",
        settings: dict[str, Any] | None = None,
    ):
        self.provider = provider
        self.model_path = model_path
        self.quantization = quantization
        self.settings = settings or {}
        self._service: MultimodalService | None = None
        self._service_lock = Lock()
        self._analysis_lock = Lock()

    def _get_service(self) -> MultimodalService:
        with self._service_lock:
            return self._load_service()

    def _load_service(self) -> MultimodalService:
        if self._service is None:
            if self.provider == "qwen_omni":
                self._service = QwenOmniService(self.model_path, self.quantization)
            elif self.provider == "minicpm":
                self._service = MiniCPMService(self.model_path)
            elif self.provider == "nvidia_nim":
                self._service = NvidiaNimMultimodalService(
                    model_id=self.settings.get(
                        "model", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"
                    ),
                    base_url=self.settings.get("base_url"),
                    max_new_tokens=self.settings.get("max_new_tokens", 4096),
                    max_video_duration_seconds=self.settings.get(
                        "max_video_duration_seconds", 120
                    ),
                    video_fps=self.settings.get("video_fps", 2),
                    max_video_frames=self.settings.get("max_video_frames", 256),
                    chat_template_kwargs=self.settings.get(
                        "chat_template_kwargs", {"enable_thinking": False}
                    ),
                )
            else:
                raise ValueError(f"Unsupported multimodal provider: {self.provider}")
        return self._service

    def analyze(self, video_path: str, audio_path: str, prompt_path: str, config: dict[str, Any]) -> dict[str, Any]:
        if self.provider == "nvidia_nim":
            return self._get_service().analyze(video_path, audio_path, prompt_path, config)
        with self._analysis_lock:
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
        self._multimodal_lock = Lock()

    def text_service(self) -> TextGenerationService:
        if self._text_service is None:
            settings = self.config.get("models", {}).get("text", {})
            provider = str(settings.get("provider", "qwen3")).strip().lower()
            if provider == "nvidia_nim":
                self._text_service = NvidiaNimTextService(
                    model_id=settings.get(
                        "model", "nvidia/nemotron-3.5-lightning-30b-a3b"
                    ),
                    generation={
                        "max_new_tokens": settings.get("max_new_tokens", 4096)
                    },
                    base_url=settings.get("base_url"),
                    chat_template_kwargs=settings.get("chat_template_kwargs"),
                )
            elif provider == "qwen3":
                self._text_service = LazyQwen3TextService(
                    settings.get("path", "./models/Qwen3-4B-FP8"),
                    self.config.get("generation", {}),
                )
            else:
                raise ValueError(f"Unsupported text provider: {provider}")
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
            text_provider = str(text_settings.get("provider", "qwen3")).strip().lower()
            if path == default_path and text_provider == "qwen3":
                service = self.text_service()
            else:
                service = LazyQwen3TextService(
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
        with self._multimodal_lock:
            if self._multimodal_service is None:
                settings = self.config.get("models", {}).get("multimodal", {})
                provider = settings.get("provider", "qwen_omni").lower()
                path = settings.get("path", self.config.get("model_path"))
                self._multimodal_service = LazyMultimodalService(
                    provider,
                    path,
                    settings.get("quantization", "none"),
                    settings,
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
