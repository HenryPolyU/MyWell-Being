from pathlib import Path
import warnings
import json
import os
import re
from typing import Any, Optional, Dict, TypedDict

from langgraph.graph import END, START, StateGraph
from transformers import AutoModelForCausalLM, AutoTokenizer
from transformers.utils import logging as hf_logging
from .rubric_scoring import score_all_indicators


# Silence known third-party warnings that are noisy in this CLI flow.
warnings.filterwarnings(
    "ignore",
    message=r"Using a slow image processor as `use_fast` is unset and a slow processor was saved with this model.*",
    category=UserWarning,
)
warnings.filterwarnings(
    "ignore",
    message=r"The `seen_tokens` attribute is deprecated and will be removed in v4\.41.*",
    category=UserWarning,
)
warnings.filterwarnings(
    "ignore",
    message=r"_check_is_size will be removed in a future PyTorch release.*",
    category=FutureWarning,
)

# Suppress non-critical Transformers logger warnings (including warning_once output).
hf_logging.set_verbosity_error()


class ConversationState(TypedDict, total=False):
    message: Dict[str, Any]
    reply: str
    raw_response: str
    error: str
    scores: Dict[str, Optional[int]]


class ConversationAgent:
    def __init__(
        self,
        model_name_or_path: str | None = None,
        prompt_file: str | None = None,
        perception_prompt_file: str | None = None,
    ):
        self.model_name_or_path = model_name_or_path or self._resolve_default_model_path()
        self.model_backend = self._resolve_default_model_backend(self.model_name_or_path)
        self.prompt_file = prompt_file
        self.perception_prompt_file = perception_prompt_file
        self.system_prompt, self.start_message = self._load_prompt(prompt_file)
        self.perception_prompt = self._load_perception_prompt(perception_prompt_file)
        self.history: list[tuple[str, str]] = []
        self.max_perception_turns = self._safe_int_env("PERCEPTION_MAX_TURNS", 99)

        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_name_or_path,
            trust_remote_code=True,
            use_fast=True
        )
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_name_or_path,
            trust_remote_code=True,
            device_map="auto" if self._cuda_available() else None,
            attn_implementation="sdpa",
            use_cache=True,
        )
        self._supports_chat_api = callable(getattr(self.model, "chat", None))
        self.conversation_graph = self._build_conversation_graph()

    def _safe_int_env(self, name: str, default: int) -> int:
        value = os.getenv(name)
        if value is None:
            return default
        try:
            parsed = int(value)
            return parsed if parsed > 0 else default
        except ValueError:
            return default

    def _resolve_default_model_path(self) -> str:
        from os import getenv

        configured = getenv("CONVERSATION_MODEL_PATH")
        if configured:
            return configured

        default_from_config = Path(__file__).resolve().parents[1] / "config" / "config.yaml"
        if default_from_config.exists():
            try:
                import yaml

                payload = yaml.safe_load(default_from_config.read_text(encoding="utf-8")) or {}
                conversation_model_path = payload.get("conversation_model_path")
                if isinstance(conversation_model_path, str) and conversation_model_path.strip():
                    return conversation_model_path.strip()
                model_path = payload.get("model_path")
                if isinstance(model_path, str) and model_path.strip():
                    return model_path.strip()
            except Exception:
                pass

        return "./models/Qwen3-4B-INT8-INT4"

    def _resolve_default_model_backend(self, model_name_or_path: str) -> str:
        from os import getenv

        configured = getenv("CONVERSATION_MODEL_BACKEND")
        if configured:
            return configured.strip().lower()

        default_from_config = Path(__file__).resolve().parents[1] / "config" / "config.yaml"
        if default_from_config.exists():
            try:
                import yaml

                payload = yaml.safe_load(default_from_config.read_text(encoding="utf-8")) or {}
                conversation_model_backend = payload.get("conversation_model_backend")
                if isinstance(conversation_model_backend, str) and conversation_model_backend.strip():
                    return conversation_model_backend.strip().lower()
            except Exception:
                pass

        model_path_lower = model_name_or_path.lower()
        if "minicpm" in model_path_lower:
            return "minicpm"
        if "qwen" in model_path_lower:
            return "qwen"
        return "generic"

    def _cuda_available(self) -> bool:
        try:
            import torch

            return torch.cuda.is_available()
        except ImportError:
            return False

    def _load_prompt(self, prompt_file: str | None) -> tuple[str, str | None]:
        if prompt_file:
            path = Path(prompt_file)
        else:
            path = Path(__file__).resolve().parents[1] / "prompts" / "shallow_prompts.txt"

        if path.exists():
            text = path.read_text(encoding="utf-8").strip()
            if text.startswith("START:"):
                first_line, _, remaining = text.partition("\n")
                return remaining.strip(), first_line[len("START:") :].strip() or None
            return text, None

        default_prompt = (
            "You are a supportive companion. Reply clearly, directly, and without self-referential headers. "
            "Use short responses and do not echo role labels."
        )
        return default_prompt, None

    def _load_perception_prompt(self, perception_prompt_file: str | None) -> str:
        if perception_prompt_file:
            path = Path(perception_prompt_file)
        else:
            path = Path(__file__).resolve().parents[1] / "prompts" / "perception_prompts.txt"
        if path.exists():
            text = path.read_text(encoding="utf-8").strip()
            if text:
                return text

        return (
            "You analyze a finished conversation between a user and a supportive companion. "
            "Provide a brief perception of the user's emotional state, main concerns, helpful signals, "
            "and suggested next support steps. Keep it concise, practical, and grounded only in the conversation."
        )

    def _extract_json_object_text(self, text: str) -> Optional[str]:
        stripped = text.strip()
        if not stripped:
            return None

        # Accept fenced output and free-form text that contains a JSON object.
        if "```" in stripped:
            fence_match = re.search(r"```(?:json)?\s*(\{[\s\S]*\})\s*```", stripped, flags=re.IGNORECASE)
            if fence_match:
                stripped = fence_match.group(1).strip()

        first_brace = stripped.find("{")
        last_brace = stripped.rfind("}")
        if first_brace == -1 or last_brace == -1 or last_brace <= first_brace:
            return None
        return stripped[first_brace : last_brace + 1]

    def _repair_common_json_issues(self, json_text: str) -> str:
        repaired = json_text
        # Remove special generation tokens (e.g., <|speak|>) that can leak into JSON.
        repaired = re.sub(r"<\|[^|>]+\|>", "", repaired)
        # Fix malformed key tokens like >evidence": [...] emitted by the model.
        repaired = re.sub(r'([\{,]\s*)>([A-Za-z_][A-Za-z0-9_]*)"\s*:', r'\1"\2":', repaired)
        # Clean up malformed commas after token stripping.
        repaired = re.sub(r",\s*,", ",", repaired)
        repaired = re.sub(r",\s*([}\]])", r"\1", repaired)
        return repaired

    def _parse_json_dict(self, text: str) -> Optional[Dict[str, Any]]:
        json_text = self._extract_json_object_text(text)
        if not json_text:
            return None

        try:
            parsed = json.loads(json_text)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

        repaired = self._repair_common_json_issues(json_text)
        if repaired != json_text:
            try:
                parsed = json.loads(repaired)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                return None

        return None

    def _normalize_model_response(self, model_response: Any) -> Optional[Dict[str, Any]]:
        if isinstance(model_response, dict):
            for key in ("content", "response", "output", "result", "perception"):
                value = model_response.get(key)
                if isinstance(value, str):
                    parsed = self._parse_json_dict(value)
                    if isinstance(parsed, dict):
                        return parsed
            return model_response

        if isinstance(model_response, str):
            parsed = self._parse_json_dict(model_response)
            if parsed is None:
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

    def _build_messages(
        self,
        system_prompt: str,
        user_input: str,
        history: list[tuple[str, str]] | None = None,
    ) -> list[dict]:
        msgs: list[dict] = [{"role": "system", "content": system_prompt}]
        if history:
            for old_user, old_reply in history:
                msgs.append({"role": "user", "content": old_user})
                msgs.append({"role": "assistant", "content": old_reply})
        msgs.append({"role": "user", "content": user_input})
        return msgs

    def _build_chat_template_prompt(
        self,
        system_prompt: str,
        user_input: str,
        history: list[tuple[str, str]] | None = None,
    ) -> Optional[str]:
        if not callable(getattr(self.tokenizer, "apply_chat_template", None)):
            return None

        messages = self._build_messages(system_prompt, user_input, history)
        try:
            return self.tokenizer.apply_chat_template(  # type: ignore[attr-defined]
                messages,
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
        except Exception:
            return None

    def _strip_thinking_block(self, text: str) -> str:
        cleaned = re.sub(r"<think>[\s\S]*?</think>", "", text, flags=re.IGNORECASE).strip()
        if cleaned:
            return cleaned
        return text.strip()

    def _run_model(
        self,
        system_prompt: str,
        user_input: str,
        history: list[tuple[str, str]] | None,
        max_new_tokens: int,
        do_sample: bool = True,
        temperature: float = 0.7,
    ) -> str:
        msgs = self._build_messages(system_prompt, user_input, history)

        if self._supports_chat_api:
            try:
                chat_kwargs = {
                    "image": None,
                    "msgs": msgs,
                    "tokenizer": self.tokenizer,
                    "omni_mode": False,
                    "enable_thinking": False,
                    "do_sample": do_sample,
                    "num_beams": 1,
                    "max_new_tokens": max_new_tokens,
                }
                if do_sample:
                    chat_kwargs["temperature"] = max(temperature, 1e-5)
                decoded = self.model.chat(**chat_kwargs)
            except TypeError:
                decoded = self.model.chat(
                    msgs=msgs,
                    tokenizer=self.tokenizer,
                    max_new_tokens=max_new_tokens,
                )

            if isinstance(decoded, tuple):
                decoded = decoded[0]
            decoded = self._strip_thinking_block(str(decoded))
        else:
            prompt = self._build_chat_template_prompt(system_prompt, user_input, history)
            if prompt is None:
                prompt = self._build_prompt(user_input, history)
                if system_prompt != self.system_prompt:
                    prompt = f"{system_prompt}\n\n{prompt}"

            inputs = self.tokenizer(prompt, return_tensors="pt")
            model_device = getattr(self.model, "device", None)
            if model_device is not None:
                inputs = {key: value.to(model_device) for key, value in inputs.items()}
            else:
                inputs = {key: value.to(self.model.device) for key, value in inputs.items()}
            input_ids = inputs["input_ids"]

            generate_kwargs = {
                "input_ids": input_ids,
                "max_new_tokens": max_new_tokens,
                "do_sample": do_sample,
                "repetition_penalty": 1.05,
            }
            if do_sample:
                generate_kwargs["temperature"] = max(temperature, 1e-5)
                generate_kwargs["top_p"] = 0.95
            else:
                generate_kwargs["num_beams"] = 1
            attention_mask = inputs.get("attention_mask")
            if attention_mask is not None:
                generate_kwargs["attention_mask"] = attention_mask
            if self.tokenizer.eos_token_id is not None:
                generate_kwargs["eos_token_id"] = self.tokenizer.eos_token_id
            pad_token_id = self.tokenizer.eos_token_id or self.tokenizer.pad_token_id
            if pad_token_id is not None:
                generate_kwargs["pad_token_id"] = pad_token_id

            output_ids = self.model.generate(**generate_kwargs)
            response_ids = output_ids[0][input_ids.shape[-1] :]
            decoded = self._strip_thinking_block(
                self.tokenizer.decode(response_ids, skip_special_tokens=True)
            )

        if decoded.startswith("Companion:"):
            decoded = decoded[len("Companion:") :].strip()
        if "User:" in decoded:
            decoded = decoded.split("User:")[0].strip()
        return decoded

    def _build_prompt(self, user_input: str, history: list[tuple[str, str]] | None = None) -> str:
        history_text = ""
        if history:
            pairs = []
            for user_message, reply in history:
                pairs.append(f"User: {user_message}\nCompanion: {reply}")
            history_text = "\n".join(pairs).strip()
            if history_text:
                history_text += "\n"

        return f"{self.system_prompt}\n\n{history_text}User: {user_input}\nCompanion:"

    def generate_response(
        self,
        user_input: str,
        history: list[tuple[str, str]] | None = None,
        max_new_tokens: int = 128,
    ) -> str:
        return self._run_model(
            self.system_prompt,
            user_input,
            history,
            max_new_tokens,
            do_sample=True,
            temperature=0.7,
        )

    def perceive_conversation(self, max_new_tokens: int = 1536) -> str:
        if not self.history:
            return "No conversation content was captured, so there is nothing to perceive."

        history_for_perception = self.history[-self.max_perception_turns :]
        transcript_lines = []
        for user_text, reply_text in history_for_perception:
            transcript_lines.append(f"User: {user_text}")
            transcript_lines.append(f"Companion: {reply_text}")

        perception_input = (
            "Perceive this completed conversation. Focus on the user's emotional tone, key themes, helpful moments, "
            "and practical next-step support.\n\nConversation:\n"
            + "\n".join(transcript_lines)
        )
        return self._run_model(
            self.perception_prompt,
            perception_input,
            history=None,
            max_new_tokens=max_new_tokens,
            do_sample=False,
        )

    def get_start_message(self) -> str | None:
        return self.start_message

    def _start_node(self, state: ConversationState) -> dict:
        msg = state.get("message") or {}
        if msg.get("type") != "start":
            return {}

        greeting = self.get_start_message() or "Hey, how are you doing today?"
        return {"reply": greeting, "raw_response": greeting}

    def _converse_node(self, state: ConversationState) -> dict:
        msg = state.get("message") or {}
        if msg.get("type") != "converse":
            return {}

        user_text = (msg.get("text") or "").strip()
        if not user_text:
            return {"error": "Missing 'text' for type='converse'."}

        reply = self.generate_response(user_text, history=self.history)
        self.history.append((user_text, reply))
        return {"reply": reply, "raw_response": reply}

    def _perceive_node(self, state: ConversationState) -> dict:
        msg = state.get("message") or {}
        if msg.get("type") != "perceive":
            return {}

        perception = self.perceive_conversation()
        result = {"reply": perception, "raw_response": perception}
        scores = self._score_model_response(perception)
        if scores is not None:
            result["scores"] = scores
        return result

    def _build_conversation_graph(self):
        builder = StateGraph(ConversationState)
        builder.add_node("start", self._start_node)
        builder.add_node("converse", self._converse_node)
        builder.add_node("perceive", self._perceive_node)
        builder.add_edge(START, "start")
        builder.add_edge("start", "converse")
        builder.add_edge("converse", "perceive")
        builder.add_edge("perceive", END)
        return builder.compile()

    def handle_message(self, message: dict) -> dict:
        try:
            msg = message if isinstance(message, dict) else {}
            if msg.get("type") not in {"start", "converse", "perceive"}:
                return {"error": "Unsupported message type. Use 'start', 'converse', or 'perceive'."}
            return self.conversation_graph.invoke({"message": msg})
        except Exception as exc:
            message = str(exc)
            if "device-side assert triggered" in message:
                return {
                    "error": (
                        "CUDA device-side assert triggered. The GPU context is now invalid for this process. "
                        "Restart the Python process and rerun with CUDA_LAUNCH_BLOCKING=1 for a precise stack trace."
                    )
                }
            return {"error": message}


if __name__ == "__main__":
    import sys

    model_path = sys.argv[1] if len(sys.argv) > 1 else "qwen-3.0"
    agent = ConversationAgent(model_path)
    print("Start message:", agent.get_start_message())