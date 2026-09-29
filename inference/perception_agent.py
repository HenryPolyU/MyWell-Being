"""Core inference engine: orchestrates loading, processing and model call."""
from typing import Callable, Optional, Dict, Any, Sequence, Tuple
import json
import time
import re
from datetime import datetime, timezone
import os
import yaml
from pathlib import Path

from .media import load_frames, load_audio, resize_frames, ensure_frame_count
from .rubric_scoring import score_all_indicators
from .validator import validate_response
from .model_contracts import MultimodalService

class InferenceEngine:
    def __init__(self, config_path: Optional[str] = None):
        cfg_path = config_path or os.path.join(os.getcwd(), "config", "config.yaml")
        self.config = self._load_config(cfg_path)

    def _load_config(self, path: str) -> Dict[str, Any]:
        if not os.path.exists(path):
            # defaults
            return {
                "model_path": "./models/MiniCPM-o-4_5-BNB-Int4",
                "max_frames": 60,
                "max_duration": 60,
                "interval_seconds": 1,
                "max_new_tokens": 768,
                "response_schema_path": os.path.join(os.getcwd(), "schemas", "schema.json"),
            }
        with open(path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        if "response_schema_path" not in cfg:
            cfg["response_schema_path"] = os.path.join(os.getcwd(), "schemas", "schema.json")
        return cfg

    def _load_response_schema(self) -> Optional[Dict[str, Any]]:
        schema_path = self.config.get("response_schema_path")
        if not schema_path or not os.path.exists(schema_path):
            return None
        try:
            with open(schema_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    def _normalize_model_response(self, model_response: Any) -> Optional[Dict[str, Any]]:
        if isinstance(model_response, dict):
            for key in ("content", "response", "output", "result"):
                value = model_response.get(key)
                if isinstance(value, str):
                    try:
                        parsed = json.loads(value)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(parsed, dict):
                        return parsed
            return model_response

        if isinstance(model_response, str):
            try:
                parsed = json.loads(model_response)
            except json.JSONDecodeError:
                return None
            if isinstance(parsed, dict):
                return parsed
            return None

        return None

    def _get_scoring_inputs(self, model_response: Any) -> Optional[Dict[str, Any]]:
        normalized = self._normalize_model_response(model_response)
        if normalized is None:
            return None

        evidence = normalized.get("evidence")
        pattern_mapping = normalized.get("pattern_mapping")

        if not isinstance(evidence, list) or not evidence:
            return None

        if isinstance(pattern_mapping, list):
            pattern_mapping_dict = {}
            for idx, item in enumerate(pattern_mapping):
                if not isinstance(item, dict):
                    continue
                indicator_name = item.get("dimension") or item.get("indicator") or f"indicator_{idx}"
                pattern_mapping_dict[indicator_name] = item
            pattern_mapping = pattern_mapping_dict
        elif not isinstance(pattern_mapping, dict):
            return None

        if not pattern_mapping:
            return None

        return {"evidence": evidence, "pattern_mapping": pattern_mapping}

    def _score_model_response(self, model_response: Any) -> Optional[Dict[str, Optional[int]]]:
        scoring_inputs = self._get_scoring_inputs(model_response)
        if scoring_inputs is None:
            return None
        return score_all_indicators(
            pattern_mapping=scoring_inputs["pattern_mapping"],
            evidence=scoring_inputs["evidence"],
        )

    def run(self, video_path: str, audio_path: str, prompt_path: str) -> Dict[str, Any]:
        """Run a complete inference and return structured JSON-like result.

        Note: model loading happens inside this method to avoid heavy imports
        at module-import time.
        """
        start_time = time.time()

        audio, sr, audio_duration = load_audio(
            audio_path,
            sr=16000,
            max_duration=self.config.get("max_duration", None),
        )

        frames, fps, frame_count, video_duration = load_frames(
            video_path,
            max_frames=self.config.get("max_frames", 60),
            max_duration=audio_duration,
        )

        if video_duration < audio_duration:
            audio = audio[: int(video_duration * sr)]
            audio_duration = video_duration

        # basic processing
        frames = resize_frames(frames, max_width=800, max_height=800)
        frames = ensure_frame_count(frames, min(len(frames), self.config.get("max_frames", 60)))

        # load prompt
        with open(prompt_path, "r", encoding="utf-8") as f:
            prompt = f.read()

        response_schema = self._load_response_schema()

        # Lazy import transformers to keep module lightweight
        try:
            from transformers import AutoModel, AutoTokenizer
            import torch
        except Exception:
            # If transformers not available, return a placeholder
            model_response = {"error": "transformers not available in environment"}
            end_time = time.time()
            exp_result = {
                "config": self.config,
                "timing": {
                    "start_time": datetime.fromtimestamp(start_time, tz=timezone.utc).isoformat(),
                    "end_time": datetime.fromtimestamp(end_time, tz=timezone.utc).isoformat(),
                    "elapsed_seconds": end_time - start_time,
                },
                "model_response": model_response,
            }
            # best-effort validation
            try:
                validate_response(exp_result)
            except Exception:
                pass
            return exp_result

        tokenizer = AutoTokenizer.from_pretrained(self.config.get("model_path"), trust_remote_code=True)

        model = AutoModel.from_pretrained(
            self.config.get("model_path"),
            trust_remote_code=True,
            attn_implementation="sdpa",
            torch_dtype=torch.bfloat16 if torch.cuda.is_available() else torch.float32,
            device_map="auto",
            init_vision=True,
            init_audio=True,
            init_tts=False,
        )
        model.eval()

        msgs = [{"role": "user", "content": frames + [audio, prompt]}]
        chat_kwargs = {
            "format": response_schema,
        } if response_schema is not None else {}

        with torch.no_grad():
            try:
                response = model.chat(
                    msgs=msgs,
                    tokenizer=tokenizer,
                    sampling=True,
                    temperature=0.7,
                    max_new_tokens=self.config.get("generation", {}).get(
                        "multimodal_max_new_tokens", 1024
                    ),
                    use_image_id=False,
                    max_slice_nums=1,
                    **chat_kwargs,
                )
            except Exception as e:
                response = {"error": str(e)}

        end_time = time.time()

        exp_result = {
            "config": self.config,
            "timing": {
                "start_time": datetime.fromtimestamp(start_time, tz=timezone.utc).isoformat(),
                "end_time": datetime.fromtimestamp(end_time, tz=timezone.utc).isoformat(),
                "elapsed_seconds": end_time - start_time,
            },
            "model_response": response,
        }

        scores = self._score_model_response(response)
        if scores is not None:
            exp_result["scores"] = scores

        # validate before returning (best-effort)
        try:
            validate_response(exp_result)
        except Exception:
            pass

        return exp_result


class PerceptionAgent(InferenceEngine):
    """Lightweight agent wrapper for perception responsibilities.

    This keeps the existing `InferenceEngine` logic intact while exposing
    an agent-style interface for a future multi-agent system.
    """

    def __init__(
        self,
        config_path: Optional[str] = None,
        agent_id: str = "perception",
        prompt_file: Optional[str] = None,
        multimodal_service: MultimodalService | None = None,
    ):
        super().__init__(config_path=config_path)
        self.agent_id = agent_id
        self.multimodal_service = multimodal_service
        generation = self.config.get("generation", {})
        self.perception_max_new_tokens = generation.get("perception_max_new_tokens", 2048)
        self.prompt_file = prompt_file or str(
            Path(__file__).resolve().parents[1] / "prompts" / "perception_prompts.txt"
        )

    def perceive(self, video_path: str | None, audio_path: str, prompt_path: str) -> Dict[str, Any]:
        """Run perception on inputs and return the same result shape as `run`."""
        if self.multimodal_service is not None:
            return self.multimodal_service.analyze(
                video_path,
                audio_path,
                prompt_path,
                self.config,
            )
        return self.run(video_path, audio_path, prompt_path)

    def perceive_text(
        self,
        answers: Dict[str, Any],
        run_model: Callable[..., str],
    ) -> Dict[str, Any]:
        """Run Qwen text perception for a text-only assessment."""
        prompt_path = self.prompt_file
        with open(prompt_path, "r", encoding="utf-8") as prompt_file:
            prompt = prompt_file.read().strip()
        assessment_text = "\n".join(
            f"{field}: {value.strip()}"
            for field, value in answers.items()
            if isinstance(value, str) and value.strip()
        )
        raw_response = run_model(
            prompt,
            "Perceive this completed written assessment.\n\n" + assessment_text,
            history=None,
            max_new_tokens=self.perception_max_new_tokens,
            do_sample=False,
        )
        model_response = self._normalize_model_response(raw_response)
        result: Dict[str, Any] = {"raw_response": raw_response}
        if model_response is not None:
            result["model_response"] = model_response
            scores = self._score_model_response(model_response)
            if scores is not None:
                result["scores"] = scores
        return result

    def _normalize_model_response(self, model_response: Any) -> Optional[Dict[str, Any]]:
        if not isinstance(model_response, str):
            return super()._normalize_model_response(model_response)

        text = model_response.strip()
        if "```" in text:
            fenced_json = re.search(r"```(?:json)?\s*(\{[\s\S]*\})\s*```", text, flags=re.IGNORECASE)
            if fenced_json:
                text = fenced_json.group(1)
        first_brace = text.find("{")
        last_brace = text.rfind("}")
        if first_brace == -1 or last_brace <= first_brace:
            return None

        json_text = text[first_brace : last_brace + 1]
        try:
            parsed = json.loads(json_text)
        except json.JSONDecodeError:
            repaired = re.sub(
                r'([\{,]\s*)>([A-Za-z_][A-Za-z0-9_]*)"\s*:',
                r'\1"\2":',
                json_text,
            )
            repaired = re.sub(r",\s*,", ",", repaired)
            repaired = re.sub(r",\s*([}\]])", r"\1", repaired)
            try:
                parsed = json.loads(repaired)
            except json.JSONDecodeError:
                return None
        return parsed if isinstance(parsed, dict) else None

    def perceive_conversation(
        self,
        conversation: Sequence[Tuple[str, str]],
        run_model: Callable[..., str],
    ) -> Dict[str, Any]:
        """Analyze a completed conversation using the supplied perception prompt."""
        if not conversation:
            return {"raw_response": "No conversation content was captured, so there is nothing to perceive."}

        if not self.prompt_file:
            raise ValueError("PerceptionAgent requires prompt_file for conversation perception")
        with open(self.prompt_file, "r", encoding="utf-8") as prompt_file:
            prompt = prompt_file.read().strip()
        if not prompt:
            raise ValueError("conversation perception prompt cannot be empty")

        transcript_lines = []
        for user_text, reply_text in conversation:
            transcript_lines.append(f"User: {user_text}")
            transcript_lines.append(f"Companion: {reply_text}")
        perception_input = (
            "Perceive this completed conversation. Focus on the user's emotional tone, key themes, helpful moments, "
            "and practical next-step support.\n\nConversation:\n"
            + "\n".join(transcript_lines)
        )
        raw_response = run_model(
            prompt,
            perception_input,
            history=None,
            max_new_tokens=self.perception_max_new_tokens,
            do_sample=False,
        )
        model_response = self._normalize_model_response(raw_response)
        result: Dict[str, Any] = {"raw_response": raw_response}
        if model_response is not None:
            result["model_response"] = model_response
            scores = self._score_model_response(model_response)
            if scores is not None:
                result["scores"] = scores
        return result

    def handle_message(self, message: Dict[str, Any]) -> Dict[str, Any]:
        """Handle a simple agent message dictionary.

        Expected message format for perception:
            {"type": "perceive", "video_path": ..., "audio_path": ..., "prompt_path": ...}

        Returns a dict containing the agent id and either `result` or `error`.
        """
        try:
            msg_type = message.get("type")
        except Exception:
            return {"agent": self.agent_id, "error": "invalid message format"}

        if msg_type == "perceive":
            video = message.get("video_path")
            audio = message.get("audio_path")
            prompt = message.get("prompt_path")
            if not video or not audio or not prompt:
                return {"agent": self.agent_id, "error": "missing required perceive fields"}
            result = self.perceive(video, audio, prompt)
            return {"agent": self.agent_id, "result": result}

        return {"agent": self.agent_id, "error": f"unsupported message type: {msg_type}"}
