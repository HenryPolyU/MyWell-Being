from pathlib import Path
import warnings
import json
import os
import re
from datetime import datetime
from typing import Any, Optional, Dict
from zoneinfo import ZoneInfo

from transformers import AutoModelForCausalLM, AutoTokenizer
from transformers.utils import logging as hf_logging
from .rubric_scoring import score_all_indicators
from .model_contracts import TextGenerationService
from .knowledge_base import PolyUResourceRetriever

_RESOURCE_FOLLOW_UP_TERMS = (
    "怎麼預約",
    "如何預約",
    "預約方式",
    "怎麼聯絡",
    "如何聯絡",
    "電話",
    "地址",
    "開放時間",
    "營業時間",
    "資格",
    "費用",
    "價錢",
    "那裡",
    "那裏",
    "那個",
    "這個",
    "他們",
    "它們",
    "how do i book",
    "how can i book",
    "where is it",
    "their phone",
    "their address",
    "their hours",
    "how much",
    "appointment",
    "eligibility",
    "contact them",
)
_WEB_SEARCH_INTENT_TERMS = (
    "搜尋",
    "搜索",
    "上網查",
    "網上查",
    "網路查",
    "search online",
    "web search",
    "look up",
)
_CURRENT_EVENT_TERMS = (
    "校園活動",
    "活動",
    "event",
    "events",
)
_RECENCY_TERMS = ("this week", "本週", "這週", "近期", "最新", "upcoming", "today", "今天")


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


class ConversationAgent:
    def __init__(
        self,
        model_name_or_path: str | None = None,
        prompt_file: str | None = None,
        text_service: TextGenerationService | None = None,
        resource_retriever: PolyUResourceRetriever | None = None,
    ):
        self.text_service = text_service
        self.resource_retriever = resource_retriever
        self.last_retrieved_resources: list[dict[str, Any]] = []
        self.model_name_or_path = model_name_or_path or self._resolve_default_model_path()
        self.model_backend = self._resolve_default_model_backend(self.model_name_or_path)
        self.prompt_file = prompt_file
        self.system_prompt, self.start_message = self._load_prompt(prompt_file)
        self.history: list[tuple[str, str]] = []

        if self.text_service is not None:
            self.tokenizer = None
            self.model = None
            self._supports_chat_api = False
            return

        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_name_or_path,
            trust_remote_code=True,
            use_fast=True
        )
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_name_or_path,
            trust_remote_code=True,
            device_map={"": 0} if self._cuda_available() else None,
            low_cpu_mem_usage=False,
            attn_implementation="sdpa",
            use_cache=True,
        )
        self._supports_chat_api = callable(getattr(self.model, "chat", None))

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
                text_settings = payload.get("models", {}).get("text", {})
                text_path = text_settings.get("path")
                if isinstance(text_path, str) and text_path.strip():
                    return text_path.strip()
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
        max_new_tokens: int | None,
        do_sample: bool = True,
        temperature: float = 0.7,
        enable_tools: bool = False,
    ) -> str:
        if self.text_service is not None:
            generate_with_web_search = getattr(
                self.text_service, "generate_with_web_search", None
            )
            generate = (
                generate_with_web_search
                if enable_tools and callable(generate_with_web_search)
                else self.text_service.generate
            )
            return generate(
                system_prompt=system_prompt,
                user_input=user_input,
                history=history,
                max_new_tokens=max_new_tokens,
                do_sample=do_sample,
                temperature=temperature,
            )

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
        max_new_tokens: int | None = None,
    ) -> str:
        return self._run_model(
            self._system_prompt_for_query(user_input, history),
            user_input,
            history,
            max_new_tokens,
            do_sample=True,
            temperature=0.7,
            enable_tools=True,
        )

    def generate_response_with_progress(
        self,
        user_input: str,
        history: list[tuple[str, str]] | None = None,
        max_new_tokens: int | None = None,
    ) -> tuple[str, dict[str, int] | None, str]:
        raw_response = self._run_model(
            self._system_prompt_for_query(user_input, history),
            user_input,
            history,
            max_new_tokens,
            do_sample=True,
            temperature=0.7,
            enable_tools=True,
        )
        parsed = self._parse_json_dict(raw_response)
        if not isinstance(parsed, dict):
            return raw_response, None, raw_response

        phase = parsed.get("phase")
        question_number = parsed.get("question_number")
        response = parsed.get("response")
        valid_phase = isinstance(phase, int) and not isinstance(phase, bool) and 0 <= phase <= 4
        valid_question = (
            isinstance(question_number, int)
            and not isinstance(question_number, bool)
            and question_number > 0
        )
        if not valid_phase or not valid_question or not isinstance(response, str) or not response.strip():
            return raw_response, None, raw_response

        return response.strip(), {"phase": phase, "question_number": question_number}, raw_response

    def _system_prompt_for_query(
        self,
        user_input: str,
        history: list[tuple[str, str]] | None = None,
    ) -> str:
        self.last_retrieved_resources = []
        grounded_prompt = (
            f"{self.system_prompt.rstrip()}\n\n"
            "For factual PolyU, campus, or nearby-place information, only state names "
            "and details found in records relevant to the current topic. If no relevant "
            "record is provided, say you do not have verified information; do not invent "
            "businesses, services, phone numbers, locations, or opening hours. Do not "
            "reuse records from an earlier, unrelated topic."
        )
        if self._is_web_search_request(user_input):
            self.last_retrieved_resources = []
            today = datetime.now(ZoneInfo("Asia/Hong_Kong")).date().isoformat()
            return (
                f"{self.system_prompt.rstrip()}\n\n"
                f"Today's date in Hong Kong is {today}. This request needs current web information. "
                "Use the web_search tool and base the answer only on its results. Do not use or "
                "cite local knowledge-base records. For event requests, list only events whose "
                "event dates are after today's date and are explicitly supported by a source; "
                "do not include events dated today or earlier, and do not confuse a page's "
                "publication date with the event date. If no future event can be verified, say so "
                "instead of listing past, same-day, or undated events. Include dates "
                "and source links only when supported by the search results."
            )
        retriever = getattr(self, "resource_retriever", None)
        if retriever is None:
            return grounded_prompt

        records = retriever.retrieve(user_input)
        if not records and history and self._is_resource_follow_up(user_input):
            previous_user_input = history[-1][0]
            if retriever.retrieve(previous_user_input):
                records = retriever.retrieve(f"{previous_user_input}\n{user_input}")
        if not records:
            return grounded_prompt
        self.last_retrieved_resources = records

        context = []
        for record in records:
            context.append(
                "\n".join(
                    (
                        f"Resource: {record.get('name_en') or record.get('name_zh', '')}",
                        f"Details: {record['rag_text']}",
                        f"Source: {record.get('source_name', '')} ({record.get('source_url', '')})",
                        f"Verified: {record.get('verified_at', 'unknown')}",
                    )
                )
            )

        return (
            f"{grounded_prompt}\n\n"
            "Relevant PolyU support-resource records for this turn follow. "
            "Use only records relevant to the current question and do not infer missing details. "
            "Preserve the response format required by the conversation mode.\n\n"
            + "\n\n".join(context)
        )

    @staticmethod
    def _is_resource_follow_up(user_input: str) -> bool:
        normalized = user_input.casefold().strip()
        return any(term.casefold() in normalized for term in _RESOURCE_FOLLOW_UP_TERMS)

    @staticmethod
    def _is_web_search_request(user_input: str) -> bool:
        normalized = user_input.casefold().strip()
        if any(term.casefold() in normalized for term in _WEB_SEARCH_INTENT_TERMS):
            return True
        asks_about_events = any(term.casefold() in normalized for term in _CURRENT_EVENT_TERMS)
        asks_for_recent_information = any(term in normalized for term in _RECENCY_TERMS)
        return asks_about_events and asks_for_recent_information

    def get_last_citations(self) -> list[dict[str, str]]:
        citations = []
        for record in getattr(self, "last_retrieved_resources", []):
            source_url = record.get("source_url")
            if not isinstance(source_url, str) or not source_url.startswith(("https://", "http://")):
                continue
            citations.append({
                "name": record.get("name_zh") or record.get("name_en") or "PolyU resource",
                "source_name": record.get("source_name") or "Source",
                "source_url": source_url,
                "verified_at": record.get("verified_at") or "Unknown",
            })
        service_citations = getattr(
            getattr(self, "text_service", None), "last_search_citations", []
        )
        if isinstance(service_citations, list):
            for citation in service_citations:
                if isinstance(citation, dict) and citation not in citations:
                    citations.append(citation)
        return citations

    def get_start_message(self) -> str | None:
        return self.start_message


if __name__ == "__main__":
    import sys

    model_path = sys.argv[1] if len(sys.argv) > 1 else "qwen-3.0"
    agent = ConversationAgent(model_path)
    print("Start message:", agent.get_start_message())