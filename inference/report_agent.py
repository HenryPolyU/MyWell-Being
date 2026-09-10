from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional


DIMENSION_LABELS = {
    "balance": "balance",
    "resilience": "resilience",
    "focus": "focus",
    "energy": "energy",
    "sleep": "sleep",
    "mood": "mood",
}


class ReportAgent:
    """Transform perception outputs into a concise, student-facing self-awareness report.

    This agent intentionally does not re-run multimodal analysis. It translates
    the Perception Agent's evidence and pattern mapping into a balanced report
    that preserves uncertainty and distinguishes observations from interpretation.
    """

    def __init__(self) -> None:
        self.dimension_order = ["balance", "resilience", "focus", "energy", "sleep", "mood"]

    @staticmethod
    def _extract_perception_payload(perception_result: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(perception_result, dict):
            return {}
        model_response = perception_result.get("model_response")
        if isinstance(model_response, dict):
            return model_response
        if any(k in perception_result for k in ("behavioral_summary", "evidence", "pattern_mapping", "audit_flags")):
            return perception_result
        return {}

    @staticmethod
    def _extract_evidence(perception_result: Dict[str, Any]) -> List[Dict[str, Any]]:
        payload = ReportAgent._extract_perception_payload(perception_result)
        evidence = payload.get("evidence", [])
        return evidence if isinstance(evidence, list) else []

    @staticmethod
    def _extract_pattern_mapping(perception_result: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
        payload = ReportAgent._extract_perception_payload(perception_result)
        pattern_mapping = payload.get("pattern_mapping", {})
        if isinstance(pattern_mapping, dict):
            return {str(k): v for k, v in pattern_mapping.items() if isinstance(v, dict)}
        if isinstance(pattern_mapping, list):
            normalized: Dict[str, Dict[str, Any]] = {}
            for idx, item in enumerate(pattern_mapping):
                if not isinstance(item, dict):
                    continue
                key = str(item.get("dimension") or item.get("indicator") or f"indicator_{idx}")
                normalized[key] = item
            return normalized
        return {}

    def generate_report(self, perception_result: Dict[str, Any]) -> Dict[str, Any]:
        model_response = self._extract_model_response(perception_result)
        pattern_mapping = self._normalize_pattern_mapping(model_response.get("pattern_mapping", {}))
        evidence = self._normalize_evidence(model_response.get("evidence", []))
        audit_flags = self._normalize_audit_flags(model_response.get("audit_flags", []))
        scores = perception_result.get("scores") if isinstance(perception_result, dict) else {}
        if not isinstance(scores, dict):
            scores = {}

        overall_summary = self._build_overall_summary(pattern_mapping, evidence, scores)
        profile = self._build_well_being_profile(pattern_mapping)
        personal_resources = self._build_personal_resources(evidence, pattern_mapping)
        areas = self._build_areas_worth_noticing(pattern_mapping)
        reflection_questions = self._build_reflection_questions(pattern_mapping, evidence)
        optional_next_steps = self._build_optional_next_steps(pattern_mapping)
        limitations = self._build_limitations(audit_flags, pattern_mapping)

        report = {
            "overall_summary": overall_summary,
            "well_being_profile": profile,
            "personal_resources": personal_resources,
            "areas_worth_noticing": areas,
            "reflection_questions": reflection_questions,
            "optional_next_steps": optional_next_steps,
            "limitations": limitations,
        }

        self._validate_report(report, pattern_mapping)
        return report

    def _extract_model_response(self, perception_result: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(perception_result, dict):
            return {}
        model_response = perception_result.get("model_response")
        if isinstance(model_response, dict):
            return model_response
        if set(perception_result).intersection({"behavioral_summary", "evidence", "pattern_mapping", "audit_flags"}):
            return perception_result
        return {}

    def _normalize_pattern_mapping(self, pattern_mapping: Any) -> Dict[str, Dict[str, Any]]:
        if isinstance(pattern_mapping, dict):
            return {str(k): v for k, v in pattern_mapping.items() if isinstance(v, dict)}
        if isinstance(pattern_mapping, list):
            normalized: Dict[str, Dict[str, Any]] = {}
            for idx, item in enumerate(pattern_mapping):
                if not isinstance(item, dict):
                    continue
                key = str(item.get("dimension") or item.get("indicator") or f"indicator_{idx}")
                normalized[key] = item
            return normalized
        return {}

    def _normalize_evidence(self, evidence: Any) -> List[Dict[str, Any]]:
        if not isinstance(evidence, list):
            return []
        return [item for item in evidence if isinstance(item, dict)]

    def _normalize_audit_flags(self, flags: Any) -> List[str]:
        if not isinstance(flags, list):
            return []
        result: List[str] = []
        for flag in flags:
            if isinstance(flag, str):
                result.append(flag)
            elif isinstance(flag, dict):
                message = flag.get("message")
                if isinstance(message, str):
                    result.append(message)
        return result

    def _build_overall_summary(self, pattern_mapping: Dict[str, Dict[str, Any]], evidence: List[Dict[str, Any]], scores: Dict[str, Any]) -> str:
        leading = []
        for dimension in self.dimension_order:
            item = pattern_mapping.get(dimension)
            if not isinstance(item, dict):
                continue
            level = str(item.get("level") or "unknown").lower()
            if level in {"low", "medium"}:
                leading.append(dimension)
        if not leading:
            positive_dims = []
            for dimension in self.dimension_order:
                item = pattern_mapping.get(dimension)
                if not isinstance(item, dict):
                    continue
                if str(item.get("level") or "unknown").lower() == "high":
                    positive_dims.append(dimension)
            if positive_dims:
                positive_phrase = ", ".join(positive_dims[:2])
                return (
                    f"This may suggest a generally engaged and constructive pattern, especially in {positive_phrase}, "
                    "while continuing to leave room for reflection on energy and recovery."
                )
            return "The session offers limited information for a confident summary, but it indicates a need for careful reflection and context before drawing firm conclusions."

        main_dim = leading[0]
        main_label = DIMENSION_LABELS.get(main_dim, main_dim)
        secondary = leading[1] if len(leading) > 1 else None
        if secondary:
            secondary_label = DIMENSION_LABELS.get(secondary, secondary)
            return (
                f"This may suggest strain in {main_label} and {secondary_label}, with the strongest signals coming from the evidence available in this interaction. "
                "The picture is best understood as a snapshot of the student's current experience rather than a diagnosis or a fixed assessment."
            )
        return (
            f"This may suggest the main pattern is in {main_label}, with the strongest evidence coming from the student's observed behavior and direct statements in this brief interaction."
        )

    def _build_well_being_profile(self, pattern_mapping: Dict[str, Dict[str, Any]]) -> List[Dict[str, str]]:
        profile: List[Dict[str, str]] = []
        for dimension in self.dimension_order:
            item = pattern_mapping.get(dimension)
            if not isinstance(item, dict):
                continue
            status = str(item.get("level") or "unknown").lower()
            rationale = str(item.get("rationale") or "").strip()

            if status == "unknown":
                summary = f"There is not enough information in this session to understand {DIMENSION_LABELS.get(dimension, dimension)} with confidence."
            else:
                if status == "low":
                    summary = self._low_level_summary(dimension, rationale)
                elif status == "medium":
                    summary = self._medium_level_summary(dimension, rationale)
                else:
                    summary = self._high_level_summary(dimension, rationale)

            reflection_question = self._reflection_question_for_dimension(dimension, status)
            profile.append({
                "dimension": dimension,
                "status": status,
                "summary": summary,
                "reflection_question": reflection_question,
            })
        return profile

    def _low_level_summary(self, dimension: str, rationale: str) -> str:
        label = DIMENSION_LABELS.get(dimension, dimension)
        if rationale:
            return f"The current observations suggest {label} may be under strain. {rationale}"
        return f"The current observations suggest {label} may be under strain in this short session."

    def _medium_level_summary(self, dimension: str, rationale: str) -> str:
        label = DIMENSION_LABELS.get(dimension, dimension)
        if rationale:
            return f"The current observations suggest {label} is mixed or variable. {rationale}"
        return f"The current observations suggest {label} is mixed or variable in this session."

    def _high_level_summary(self, dimension: str, rationale: str) -> str:
        label = DIMENSION_LABELS.get(dimension, dimension)
        if rationale:
            return f"The current observations suggest {label} is relatively stable or strong. {rationale}"
        return f"The current observations suggest {label} is relatively stable or strong in this session."

    def _reflection_question_for_dimension(self, dimension: str, status: str) -> str:
        if status == "unknown":
            return f"What information would help you understand your {DIMENSION_LABELS.get(dimension, dimension)} pattern more clearly?"
        if dimension == "balance":
            return "What parts of your routine or responsibilities feel most out of sync right now?"
        if dimension == "resilience":
            return "When setbacks continue, what usually helps you regain a sense of direction?"
        if dimension == "focus":
            return "What kinds of situations help you feel most present and able to focus?"
        if dimension == "energy":
            return "What tends to drain or restore your energy in the middle of a difficult stretch?"
        if dimension == "sleep":
            return "How has your rest or nighttime routine been affecting how you feel during the day?"
        if dimension == "mood":
            return "What patterns in your environment or routine seem to affect your mood most?"
        return "What does this pattern feel like from your perspective?"

    def _build_personal_resources(self, evidence: List[Dict[str, Any]], pattern_mapping: Dict[str, Dict[str, Any]]) -> List[str]:
        resources: List[str] = []
        seen: set[str] = set()

        for item in evidence:
            observed = str(item.get("observed_behavior") or "").strip()
            lower = observed.lower()
            if not observed:
                continue
            positive_signals = (
                "engaged",
                "interest",
                "enthusiastic",
                "active",
                "continued",
                "participated",
                "articulated",
                "supported",
                "expressed",
                "leaned forward",
                "constructive",
                "sustained",
                "clarity",
                "reflective",
                "steady",
            )
            if any(token in lower for token in positive_signals):
                sentence = f"The student showed sustained engagement and clear reflection in the conversation: {observed}"
                if sentence not in seen:
                    resources.append(sentence)
                    seen.add(sentence)

        for dimension, item in pattern_mapping.items():
            if not isinstance(item, dict):
                continue
            level = str(item.get("level") or "unknown").lower()
            if level == "high":
                label = DIMENSION_LABELS.get(dimension, dimension)
                sentence = f"The student's {label} appears relatively strong in this session based on the available evidence."
                if sentence not in seen:
                    resources.append(sentence)
                    seen.add(sentence)

        if not resources:
            return ["The available evidence does not show a clearly supported personal resource in this observation."]
        return resources[:4]

    def _build_areas_worth_noticing(self, pattern_mapping: Dict[str, Dict[str, Any]]) -> List[str]:
        areas: List[str] = []
        for dimension in self.dimension_order:
            item = pattern_mapping.get(dimension)
            if not isinstance(item, dict):
                continue
            level = str(item.get("level") or "unknown").lower()
            if level in {"low", "medium"}:
                label = DIMENSION_LABELS.get(dimension, dimension)
                if dimension == "sleep":
                    if level == "unknown":
                        continue
                rationale = str(item.get("rationale") or "").strip()
                if rationale:
                    areas.append(f"{label.title()} appears to be an area worth noticing: {rationale}")
                else:
                    areas.append(f"{label.title()} appears to be an area worth noticing in this session.")
        return areas[:4]

    def _build_reflection_questions(self, pattern_mapping: Dict[str, Dict[str, Any]], evidence: List[Dict[str, Any]]) -> List[str]:
        questions: List[str] = []
        for dimension in self.dimension_order:
            item = pattern_mapping.get(dimension)
            if not isinstance(item, dict):
                continue
            level = str(item.get("level") or "unknown").lower()
            if level == "unknown":
                questions.append(self._reflection_question_for_dimension(dimension, "unknown"))
                continue
            if level in {"low", "medium"}:
                questions.append(self._reflection_question_for_dimension(dimension, level))

        if not questions:
            questions = [
                "What part of this experience feels most meaningful or difficult to make sense of?",
                "Which patterns felt most noticeable to you during this conversation?",
            ]
        return questions[:4]

    def _build_optional_next_steps(self, pattern_mapping: Dict[str, Dict[str, Any]]) -> List[str]:
        suggestions: List[str] = []
        for dimension in self.dimension_order:
            item = pattern_mapping.get(dimension)
            if not isinstance(item, dict):
                continue
            if str(item.get("level") or "unknown").lower() in {"low", "medium"}:
                if dimension == "sleep":
                    suggestions.append("Consider noticing whether rest and daytime fatigue are connected, and whether an earlier or more consistent routine could help support energy and focus.")
                elif dimension == "balance":
                    suggestions.append("Consider whether part of the challenge is too much pressure or too little recovery time, and where a small reset could help.")
                elif dimension == "resilience":
                    suggestions.append("Consider what helps you regain momentum after setbacks and which supports you already rely on.")
                elif dimension == "mood":
                    suggestions.append("Consider paying attention to the situations, routines, or conversations that most affect your mood and stress levels.")

        if not suggestions:
            suggestions.append("Use this reflection to notice what feels supportive, what feels heavy, and what patterns you want to check in your own experience.")
        return suggestions[:3]

    def _build_limitations(self, audit_flags: List[str], pattern_mapping: Dict[str, Dict[str, Any]]) -> List[str]:
        limitations: List[str] = []
        for flag in audit_flags:
            lowered = flag.lower()
            if "short video clip" in lowered or "short segment" in lowered:
                limitations.append("This reflection is based on a short video clip, so it may not capture the full context of the student's experience.")
            elif "missing" in lowered or "not capture" in lowered or "limited" in lowered:
                limitations.append("The available information is limited, so some parts of the experience may be missing from this report.")
            else:
                limitations.append(flag)

        if not limitations:
            limitations.append("This reflection is limited to the information available in this session.")

        if any(str(item.get("level") or "unknown").lower() == "unknown" for item in pattern_mapping.values()):
            limitations.append("Some dimensions remain unknown because there was not enough direct evidence in the session.")
        return limitations[:4]

    def _validate_report(self, report: Dict[str, Any], pattern_mapping: Dict[str, Dict[str, Any]]) -> None:
        text = " ".join(
            str(value).lower() for value in self._flatten_report(report)
        )

        # Guardrail: if a dimension is explicitly unknown, the report must leave it unknown.
        for dimension, item in pattern_mapping.items():
            if not isinstance(item, dict):
                continue
            if str(item.get("level") or "unknown").lower() == "unknown":
                if "poor sleep" in text or "sleep is poor" in text:
                    raise ValueError("Unknown sleep evidence must not be converted into a negative sleep claim.")

        if "overall score" in text:
            raise ValueError("The report must not calculate or display a new aggregate psychological score.")
        if "you have depression" in text or "you have anxiety disorder" in text or "you are clinically depressed" in text:
            raise ValueError("The report must not provide a diagnosis.")
        if "best treatment" in text or "dbt is the best" in text or "cbt is the best" in text:
            raise ValueError("The report must not recommend a single therapy as the best treatment.")

    def _flatten_report(self, obj: Any) -> Iterable[str]:
        if isinstance(obj, dict):
            for value in obj.values():
                yield from self._flatten_report(value)
        elif isinstance(obj, list):
            for item in obj:
                yield from self._flatten_report(item)
        else:
            yield str(obj)
