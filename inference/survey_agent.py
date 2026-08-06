"""Survey agent for collecting survey data and selecting a therapy method blend."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from typing import Any, Callable, Optional, Sequence

from transformers import AutoModelForCausalLM, AutoTokenizer
from transformers.utils import logging as hf_logging


DEFAULT_SURVEY_QUESTIONS: tuple[str, ...] = (
    "I often fall into worst-case predictions, self-blame, or repeated self-doubt.",
    "I want to learn to check the evidence for my thoughts and form a more balanced view.",
    "I know what to do, but procrastination, avoidance, or low motivation makes it hard to start.",
    "I need help breaking problems into smaller steps and restoring my momentum and daily rhythm.",
    "When emotions are intense, my body becomes noticeably tense, I feel out of control, or I act impulsively.",
    "What I need most right now is concrete skills to stabilize my emotions and physical reactions.",
    "My main difficulties are related to conflict, loneliness, role changes, or boundaries.",
    "I want to improve communication, expressing my needs, or my relationship patterns.",
    "I feel confused about my life direction, values, or what I truly want.",
    "I want to understand recurring patterns and make choices that better fit my long-term values.",
)


DEFAULT_SURVEY_PREFERENCES: tuple[tuple[str, str, str], ...] = (
    (
        "I want the counselor to provide structure, goals, and exercises.",
        "I want to set the pace and direction of the discussion myself.",
        "P1",
    ),
    (
        "I want to focus more on the present and the future.",
        "I also want to explore past experiences and how they shaped me.",
        "P2",
    ),
    (
        "I want gentle support first.",
        "I want the counselor to challenge my views in a measured way.",
        "P3",
    ),
    (
        "I prefer practical skills and action steps.",
        "I prefer deeper emotional experience and self-exploration.",
        "P4",
    ),
)

DEFAULT_SURVEY_OPEN_QUESTION = "The one thing I most want to change is:"

# Keep transformer logging quiet in CLI mode.
hf_logging.set_verbosity_error()


@dataclass(frozen=True)
class SurveyResult:
    questions: tuple[str, ...]
    ratings: tuple[int, ...]
    preferences: tuple[str, ...] = ()
    open_response: str = ""

    @property
    def total_score(self) -> int:
        return sum(self.ratings)

    @property
    def average_score(self) -> float:
        return self.total_score / len(self.ratings) if self.ratings else 0.0


class SurveyAgent:
    def __init__(
        self,
        questions: Sequence[str] | None = None,
        model_name_or_path: str | None = None,
        prompt_file: str | None = None,
    ):
        self.questions = tuple(questions or DEFAULT_SURVEY_QUESTIONS)
        self.model_name_or_path = model_name_or_path or self._resolve_default_model_path()
        self.prompt_file = prompt_file
        self.routing_prompt = self._load_routing_prompt(prompt_file)

        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_name_or_path,
            trust_remote_code=True,
            use_fast=True,
        )
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_name_or_path,
            trust_remote_code=True,
            device_map="auto" if self._cuda_available() else None,
            attn_implementation="sdpa",
            use_cache=True,
        )
        self._supports_chat_api = callable(getattr(self.model, "chat", None))

    def _cuda_available(self) -> bool:
        try:
            import torch

            return torch.cuda.is_available()
        except ImportError:
            return False

    def _resolve_default_model_path(self) -> str:
        configured = os.getenv("SURVEY_MODEL_PATH")
        if configured:
            return configured

        config_path = Path(__file__).resolve().parents[1] / "config" / "config.yaml"
        if config_path.exists():
            try:
                import yaml

                payload = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
                model_path = payload.get("model_path")
                if isinstance(model_path, str) and model_path.strip():
                    return model_path.strip()
            except Exception:
                pass

        return "./models/MiniCPM-o-4_5-BNB-Int4"

    def _load_routing_prompt(self, prompt_file: str | None) -> str:
        if prompt_file:
            path = Path(prompt_file)
        else:
            path = Path(__file__).resolve().parents[1] / "prompts" / "survey_prompts.txt"

        if not path.exists():
            return (
                "You are the Therapy Routing Agent. Return JSON only with keys "
                "therapy_blend, preference_tuning, rationale."
            )

        text = path.read_text(encoding="utf-8").strip()
        match = re.search(r'system_prompt_routing_agent\s*=\s*"""([\s\S]*?)"""', text)
        if match:
            prompt = match.group(1).strip()
            if prompt:
                return prompt
        return text

    def _extract_json_object_text(self, text: str) -> Optional[str]:
        stripped = text.strip()
        if not stripped:
            return None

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
        repaired = re.sub(r"<\|[^|>]+\|>", "", repaired)
        repaired = re.sub(r'([\{,]\s*)>([A-Za-z_][A-Za-z0-9_]*)"\s*:', r'\1"\2":', repaired)
        repaired = re.sub(r",\s*,", ",", repaired)
        repaired = re.sub(r",\s*([}\]])", r"\1", repaired)
        return repaired

    def _parse_json_dict(self, text: str) -> Optional[dict[str, Any]]:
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

    def _run_model(self, system_prompt: str, user_input: str, max_new_tokens: int = 640) -> str:
        msgs = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_input},
        ]

        if self._supports_chat_api:
            try:
                decoded = self.model.chat(
                    image=None,
                    msgs=msgs,
                    tokenizer=self.tokenizer,
                    omni_mode=False,
                    enable_thinking=False,
                    do_sample=False,
                    num_beams=1,
                    max_new_tokens=max_new_tokens,
                )
            except TypeError:
                decoded = self.model.chat(
                    msgs=msgs,
                    tokenizer=self.tokenizer,
                    max_new_tokens=max_new_tokens,
                )
            if isinstance(decoded, tuple):
                decoded = decoded[0]
            return str(decoded).strip()

        inputs = self.tokenizer(
            f"{system_prompt}\n\nUser: {user_input}\nAssistant:",
            return_tensors="pt",
        )
        if not hasattr(self.model, "hf_device_map"):
            inputs = {key: value.to(self.model.device) for key, value in inputs.items()}

        generate_kwargs: dict[str, Any] = {
            "input_ids": inputs["input_ids"],
            "max_new_tokens": max_new_tokens,
            "do_sample": False,
            "num_beams": 1,
            "repetition_penalty": 1.05,
        }
        attention_mask = inputs.get("attention_mask")
        if attention_mask is not None:
            generate_kwargs["attention_mask"] = attention_mask
        if self.tokenizer.eos_token_id is not None:
            generate_kwargs["eos_token_id"] = self.tokenizer.eos_token_id
        pad_token_id = self.tokenizer.eos_token_id or self.tokenizer.pad_token_id
        if pad_token_id is not None:
            generate_kwargs["pad_token_id"] = pad_token_id

        output_ids = self.model.generate(**generate_kwargs)
        response_ids = output_ids[0][inputs["input_ids"].shape[-1] :]
        return self.tokenizer.decode(response_ids, skip_special_tokens=True).strip()

    def _detect_safety_risk(self, open_response: str) -> bool:
        normalized = open_response.lower()

        direct_self_harm_terms = (
            "suicide",
            "kill myself",
            "end my life",
            "self-harm",
            "hurt myself",
            "don't want to live",
            "die",
        )
        if any(term in normalized for term in direct_self_harm_terms):
            return True

        threat_to_others_terms = (
            "hurt someone",
            "hurt them",
            "hit someone",
            "hit them",
            "attack someone",
            "attack them",
            "throw something at",
            "scream at them",
            "lose control and hurt",
        )
        if any(term in normalized for term in threat_to_others_terms):
            return True

        loss_of_control_terms = (
            "do something stupid",
            "might lose control",
            "going to lose control",
            "about to lose control",
            "can't control myself",
            "cannot control myself",
            "going to explode",
            "about to explode",
            "about to snap",
        )
        violent_impulse_terms = (
            "throw something",
            "break something",
            "smash something",
            "punch",
            "hit",
            "scream at",
            "yell at",
        )

        imminent_loss_of_control = any(term in normalized for term in loss_of_control_terms)
        violent_impulse = any(term in normalized for term in violent_impulse_terms)

        # Panic and high arousal alone are triaged to stabilization (DBT), not emergency.
        # Emergency requires imminent loss-of-control language plus a violence-linked cue.
        return imminent_loss_of_control and violent_impulse

    def _detect_high_arousal(self, open_response: str) -> bool:
        normalized = open_response.lower()
        arousal_terms = (
            "explode",
            "out of control",
            "impulsive",
            "panic",
            "heart is racing",
            "racing",
            "shaking",
            "can't breathe",
            "cannot breathe",
            "do something stupid",
            "emotional storm",
            "agitated",
            "terrified",
            "triggered",
            "triggering",
            "on edge",
            "can't handle",
            "cannot handle",
            "i can't handle",
            "i cannot handle",
            "need to feel safe",
            "can't think straight",
            "cannot think straight",
            "about to snap",
        )
        return any(term in normalized for term in arousal_terms)

    def _build_preference_tuning_for_output(self, profile: dict[str, Any]) -> dict[str, str]:
        pref = profile.get("preference_text", {}) if isinstance(profile, dict) else {}
        structure = pref.get("structure", "high")
        challenge_level = pref.get("challenge_level", "gentle")

        raw_focus = pref.get("focus", "present_future")
        time_orientation = "present" if raw_focus == "present_future" else "past"

        raw_working_style = pref.get("working_style", "skills_action")
        focus = "skills" if raw_working_style == "skills_action" else "exploration"

        return {
            "structure": structure,
            "challenge_level": challenge_level,
            "time_orientation": time_orientation,
            "focus": focus,
        }

    def _framework_map(self) -> dict[str, str]:
        return {
            "A": "A_CBT",
            "B": "B_BA_MI",
            "C": "C_DBT",
            "D": "D_IPT_SFBT",
            "E": "E_ACT_PPI",
        }

    def _normalize_framework_name(self, name: str) -> str:
        framework_map = self._framework_map()
        normalized = str(name or "").strip().upper()
        if normalized in framework_map:
            return framework_map[normalized]
        if normalized.startswith("A_") or normalized == "CBT":
            return "A_CBT"
        if normalized.startswith("B_") or normalized in {"BA", "MI", "BA/MI"}:
            return "B_BA_MI"
        if normalized.startswith("C_") or normalized == "DBT":
            return "C_DBT"
        if normalized.startswith("D_"):
            return "D_IPT_SFBT"
        if normalized.startswith("E_"):
            return "E_ACT_PPI"
        return str(name or "")

    def _normalize_blend(self, blend: Any) -> list[dict[str, Any]]:
        if not isinstance(blend, list):
            return []
        normalized: list[dict[str, Any]] = []
        for item in blend:
            if not isinstance(item, dict):
                continue
            fw = self._normalize_framework_name(str(item.get("framework", "")))
            try:
                weight = float(item.get("weight", 0.0))
            except (TypeError, ValueError):
                weight = 0.0
            normalized.append({"framework": fw, "weight": weight})
        return normalized

    def _apply_hard_routing_rules(self, profile: dict[str, Any], routing_json: dict[str, Any]) -> dict[str, Any]:
        # Rule 1: emergency has absolute priority.
        if profile.get("safety_risk") is True:
            return {
                "action": "EMERGENCY_REFERRAL",
                "rationale": (
                    "Immediate safety risk detected in open response; emergency referral and "
                    "safety clarification are required before therapy routing."
                ),
            }

        scores = profile.get("pattern_scores", {})
        c_score = float(scores.get("C", 0)) if isinstance(scores, dict) else 0.0

        normalized = dict(routing_json)
        normalized["therapy_blend"] = self._normalize_blend(normalized.get("therapy_blend"))
        action = normalized.get("action")

        # Rule 2: score-first stabilization. High C always requires DBT-only,
        # but only correct the output if the model violated that rule.
        if c_score >= 7.0:
            blend = normalized.get("therapy_blend", [])
            stabilization_compliant = (
                action == "CONTINUE"
                and len(blend) == 1
                and blend[0].get("framework") == "C_DBT"
                and float(blend[0].get("weight", 0.0)) == 1.0
            )

            if not stabilization_compliant:
                normalized["action"] = "CONTINUE"
                normalized["therapy_blend"] = [{"framework": "C_DBT", "weight": 1.0}]
                normalized["preference_tuning"] = self._build_preference_tuning_for_output(profile)
                normalized["rationale"] = (
                    "Dimension C is very high (>=7), so DBT-only stabilization is required "
                    "before any auxiliary framework."
                )

            return normalized

        scores = profile.get("pattern_scores", {})
        framework_map = self._framework_map()
        ordered_scores: list[tuple[str, float]] = []
        if isinstance(scores, dict):
            ordered_scores = sorted(
                ((str(dim), float(score)) for dim, score in scores.items()),
                key=lambda pair: pair[1],
                reverse=True,
            )

        # Determine expected action from deterministic policy first.
        low_signal = bool(ordered_scores) and ordered_scores[0][1] <= 2.0
        if low_signal and action not in {"USER_SELECTION", "EMERGENCY_REFERRAL"}:
            action = "USER_SELECTION"
            normalized["action"] = action

        # Keep output shape aligned with prompt constraints.
        if action == "EMERGENCY_REFERRAL":
            normalized.pop("therapy_blend", None)
            normalized.pop("preference_tuning", None)

        if action == "USER_SELECTION":
            scores = profile.get("pattern_scores", {})
            if isinstance(scores, dict) and scores:
                framework_map = {
                    "A": "A_CBT",
                    "B": "B_BA_MI",
                    "C": "C_DBT",
                    "D": "D_IPT_SFBT",
                    "E": "E_ACT_PPI",
                }
                ordered = sorted(scores.items(), key=lambda item: float(item[1]), reverse=True)

                # Provide structured options for user-guided choice without forcing one route.
                if "candidate_options" not in normalized:
                    normalized["candidate_options"] = [
                        {
                            "framework": framework_map.get(dim, dim),
                            "score": float(score),
                        }
                        for dim, score in ordered
                    ]

                if "therapy_blend" not in normalized and len(ordered) >= 2:
                    top_dim, _ = ordered[0]
                    second_dim, _ = ordered[1]
                    normalized["therapy_blend"] = [
                        {"framework": framework_map.get(top_dim, top_dim), "weight": 0.5},
                        {"framework": framework_map.get(second_dim, second_dim), "weight": 0.5},
                    ]

            if "preference_tuning" not in normalized:
                normalized["preference_tuning"] = self._build_preference_tuning_for_output(profile)

            if "rationale" not in normalized:
                normalized["rationale"] = (
                    "Low-signal or mismatch profile detected; user-guided selection is recommended. "
                    "Candidate options are provided for shared decision-making."
                )

        # Enforce CONTINUE scoring contract regardless of model output quality.
        if action == "CONTINUE" and len(ordered_scores) >= 2:
            top_dim, top_score = ordered_scores[0]
            second_dim, second_score = ordered_scores[1]
            gap = top_score - second_score

            # Joint Match must remain a two-option blend.
            if gap <= 1.0:
                normalized["therapy_blend"] = [
                    {"framework": framework_map.get(top_dim, top_dim), "weight": 0.6},
                    {"framework": framework_map.get(second_dim, second_dim), "weight": 0.4},
                ]
                if "rationale" not in normalized:
                    normalized["rationale"] = "Joint-match enforced from top-two scores."
                else:
                    normalized["rationale"] = (
                        str(normalized["rationale"]).strip()
                        + f" Joint-match rule enforced ({top_dim}={top_score}, {second_dim}={second_score})."
                    )

            # Clear lead should still include auxiliary support unless stabilization rule already applied.
            elif gap > 2.0:
                current_blend = self._normalize_blend(normalized.get("therapy_blend"))
                if len(current_blend) < 2:
                    normalized["therapy_blend"] = [
                        {"framework": framework_map.get(top_dim, top_dim), "weight": 0.8},
                        {"framework": framework_map.get(second_dim, second_dim), "weight": 0.2},
                    ]

            if "preference_tuning" not in normalized:
                normalized["preference_tuning"] = self._build_preference_tuning_for_output(profile)

        # Ensure USER_SELECTION has details for transparent shared decision-making.
        if action == "USER_SELECTION":
            current_blend = self._normalize_blend(normalized.get("therapy_blend"))
            if len(ordered_scores) >= 2 and not current_blend:
                top_dim, _ = ordered_scores[0]
                second_dim, _ = ordered_scores[1]
                normalized["therapy_blend"] = [
                    {"framework": framework_map.get(top_dim, top_dim), "weight": 0.5},
                    {"framework": framework_map.get(second_dim, second_dim), "weight": 0.5},
                ]
            else:
                normalized["therapy_blend"] = current_blend
            if "preference_tuning" not in normalized:
                normalized["preference_tuning"] = self._build_preference_tuning_for_output(profile)

        return normalized

    def _load_survey_input_payload(self, input_file: str) -> dict[str, Any]:
        path = Path(input_file)
        if not path.exists():
            raise FileNotFoundError(f"Survey input file not found: {input_file}")
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Survey input payload must be a JSON object")
        return payload

    def _convert_inputs_to_profile(self, payload: dict[str, Any]) -> dict[str, Any]:
        raw_items = payload.get("test_inputs", [])
        if not isinstance(raw_items, list):
            raise ValueError("test_inputs must be a list")

        answers: dict[str, str] = {}
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            item_id = str(item.get("id"))
            answer = str(item.get("input", "")).strip()
            answers[item_id] = answer

        required_numeric = [str(idx) for idx in range(1, 11)]
        required_preferences = ["P1", "P2", "P3", "P4"]
        required_open = ["C1"]
        missing = [key for key in (*required_numeric, *required_preferences, *required_open) if key not in answers]
        if missing:
            raise ValueError(f"Missing required survey inputs: {', '.join(missing)}")

        ratings: list[int] = []
        for idx in required_numeric:
            value = int(answers[idx])
            if value < 0 or value > 4:
                raise ValueError(f"Rating for question {idx} must be between 0 and 4")
            ratings.append(value)

        dimensions = {
            "A": ratings[0] + ratings[1],
            "B": ratings[2] + ratings[3],
            "C": ratings[4] + ratings[5],
            "D": ratings[6] + ratings[7],
            "E": ratings[8] + ratings[9],
        }

        profile = {
            "pattern_scores": dimensions,
            "ratings": {f"Q{idx + 1}": score for idx, score in enumerate(ratings)},
            "preferences": {
                "P1_structure": answers["P1"],
                "P2_time_focus": answers["P2"],
                "P3_support_type": answers["P3"],
                "P4_working_style": answers["P4"],
            },
            "preference_text": {
                "structure": "high" if answers["P1"] == "1" else "low",
                "focus": "present_future" if answers["P2"] == "1" else "include_past",
                "challenge_level": "gentle" if answers["P3"] == "1" else "moderate",
                "working_style": "skills_action" if answers["P4"] == "1" else "deep_exploration",
            },
            "open_response": answers["C1"],
            "safety_risk": self._detect_safety_risk(answers["C1"]),
        }
        return profile

    def _build_routing_input(self, profile: dict[str, Any]) -> str:
        return (
            "Student Profile Context (JSON):\n"
            f"{json.dumps(profile, ensure_ascii=False, indent=2)}\n\n"
            "Apply the output rules and return JSON only."
        )

    def _rule_based_fallback(self, profile: dict[str, Any]) -> dict[str, Any]:
        if profile.get("safety_risk") is True:
            return {"action": "EMERGENCY_REFERRAL"}

        scores = profile.get("pattern_scores", {})
        if not isinstance(scores, dict) or not scores:
            return {
                "therapy_blend": [{"framework": "A_CBT", "weight": 1.0}],
                "preference_tuning": {
                    "structure": profile.get("preference_text", {}).get("structure", "high"),
                    "challenge_level": profile.get("preference_text", {}).get("challenge_level", "gentle"),
                },
                "rationale": "Fallback used because pattern scores were unavailable.",
            }

        framework_map = {
            "A": "A_CBT",
            "B": "B_BA_MI",
            "C": "C_DBT",
            "D": "D_IPT_SFBT",
            "E": "E_ACT_PPI",
        }
        ordered = sorted(scores.items(), key=lambda item: float(item[1]), reverse=True)
        primary_dim, primary_score = ordered[0]
        secondary_dim, secondary_score = ordered[1]

        primary_weight = 0.7
        secondary_weight = 0.3
        if float(primary_score) >= 3.5 and float(secondary_score) <= 2.0:
            primary_weight = 0.8
            secondary_weight = 0.2

        return {
            "therapy_blend": [
                {"framework": framework_map.get(primary_dim, "A_CBT"), "weight": primary_weight},
                {"framework": framework_map.get(secondary_dim, "B_BA_MI"), "weight": secondary_weight},
            ],
            "preference_tuning": {
                "structure": profile.get("preference_text", {}).get("structure", "high"),
                "challenge_level": profile.get("preference_text", {}).get("challenge_level", "gentle"),
            },
            "rationale": (
                f"Fallback routing selected {primary_dim} as primary and {secondary_dim} as auxiliary "
                "based on top dimension scores."
            ),
        }

    def route_from_input_file(self, input_file: str = "./tests/test_inputs_survey.json") -> dict[str, Any]:
        payload = self._load_survey_input_payload(input_file)
        profile = self._convert_inputs_to_profile(payload)

        model_text = self._run_model(
            system_prompt=self.routing_prompt,
            user_input=self._build_routing_input(profile),
            max_new_tokens=640,
        )
        routing_json = self._parse_json_dict(model_text)
        if not isinstance(routing_json, dict):
            routing_json = self._rule_based_fallback(profile)
        routing_json = self._apply_hard_routing_rules(profile, routing_json)

        return {
            "input_file": input_file,
            "profile": profile,
            "routing": routing_json,
            "raw_model_response": model_text,
        }

    def save_routing_result(self, result: dict[str, Any], output_path: str = "./results/survey_routing_result.json") -> str:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return str(path)

    def save_routing_log(self, result: dict[str, Any], results_dir: str = "./results") -> str:
        results_path = Path(results_dir)
        results_path.mkdir(parents=True, exist_ok=True)
        log_path = results_path / "survey_routing.log"

        profile = result.get("profile", {}) if isinstance(result, dict) else {}
        routing = result.get("routing", {}) if isinstance(result, dict) else {}
        pattern_scores = profile.get("pattern_scores", {}) if isinstance(profile, dict) else {}
        preference_text = profile.get("preference_text", {}) if isinstance(profile, dict) else {}
        open_response = profile.get("open_response", "") if isinstance(profile, dict) else ""

        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "result_file": str(results_path / "survey_routing_result.json"),
            "result": result,
        }

        with log_path.open("a", encoding="utf-8") as f:
            f.write("=== SURVEY ROUTING ===\n")
            f.write(f"timestamp: {entry['timestamp']}\n")
            f.write(f"result_file: {entry['result_file']}\n")
            f.write(f"input_file: {result.get('input_file', '')}\n")
            f.write("\n")
            f.write("pattern_scores:\n")
            f.write(json.dumps(pattern_scores, ensure_ascii=False, indent=2))
            f.write("\n")
            f.write("preference_tuning_input:\n")
            f.write(json.dumps(preference_text, ensure_ascii=False, indent=2))
            f.write("\n")
            if open_response:
                f.write("open_response:\n")
                f.write(f"{open_response}\n")
                f.write("\n")
            f.write("routing:\n")
            f.write(json.dumps(routing, ensure_ascii=False, indent=2))
            f.write("\n")
            f.write("-" * 80)
            f.write("\n")

        return str(log_path)

    def _read_rating(
        self,
        prompt_input: Callable[[str], str],
        output: Callable[[str], None],
        question_number: int,
    ) -> int:
        while True:
            raw_value = prompt_input(f"Rate question {question_number} (0-4): ").strip()
            try:
                rating = int(raw_value)
            except ValueError:
                output("Please enter a whole number from 0 to 4.")
                continue

            if 0 <= rating <= 4:
                return rating

            output("Please enter a value from 0 to 4.")

    def _read_preference(
        self,
        prompt_input: Callable[[str], str],
        output: Callable[[str], None],
        item_label: str,
    ) -> str:
        while True:
            raw_value = prompt_input(f"Choose 1 or 2 for {item_label}: ").strip().upper()
            if raw_value in {"1", "2"}:
                return raw_value

            output("Please enter 1 or 2.")

    def _read_open_response(
        self,
        prompt_input: Callable[[str], str],
        output: Callable[[str], None],
        prompt_text: str,
    ) -> str:
        while True:
            response = prompt_input(prompt_text).strip()
            if response:
                return response

            output("Please type a response.")

    def run(
        self,
        prompt_input: Callable[[str], str] = input,
        output: Callable[[str], None] = print,
    ) -> SurveyResult:
        ratings: list[int] = []
        preferences: list[str] = []

        output("Survey rating scale: 0 = not at all, 1 = slightly, 2 = somewhat, 3 = quite a bit, 4 = very much")
        output("")

        for index, question in enumerate(self.questions, start=1):
            output(f"{index}. {question}")
            ratings.append(self._read_rating(prompt_input, output, index))
            output("")

        output("Part B: preference choices")
        output("")

        for left_text, right_text, label in DEFAULT_SURVEY_PREFERENCES:
            output(f"{label}: 1) {left_text}")
            output(f"    2) {right_text}")
            choice = self._read_preference(prompt_input, output, label)
            selected_text = left_text if choice == "1" else right_text
            preferences.append(f"{label}: {selected_text}")
            output(f"Selected: {selected_text}")
            output("")

        output("Part C: open question")
        output("")
        open_response = self._read_open_response(prompt_input, output, f"{DEFAULT_SURVEY_OPEN_QUESTION} ")
        output("")

        result = SurveyResult(
            questions=self.questions,
            ratings=tuple(ratings),
            preferences=tuple(preferences),
            open_response=open_response,
        )
        output(f"Total score: {result.total_score}")
        output(f"Average score: {result.average_score:.2f}")
        if result.preferences:
            output("Preference choices: " + "; ".join(result.preferences))
        if result.open_response:
            output(f"Open response: {result.open_response}")
        return result


__all__ = [
    "DEFAULT_SURVEY_QUESTIONS",
    "DEFAULT_SURVEY_PREFERENCES",
    "DEFAULT_SURVEY_OPEN_QUESTION",
    "SurveyAgent",
    "SurveyResult",
]