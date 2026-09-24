from __future__ import annotations

import logging
from typing import Any, Dict, List, TypedDict

from langgraph.graph import END, START, StateGraph

from inference.perception_agent import PerceptionAgent
from inference.report_agent import ReportAgent
from inference.system_logging import log_workflow_event, log_workflow_node


class AssessmentState(TypedDict, total=False):
    video_path: str
    audio_path: str
    prompt_path: str
    text_answers: Dict[str, Any]
    text_run_model: Any
    multimodal_service: Any
    perception_result: Dict[str, Any]
    scores: Dict[str, Any]
    evidence: List[Dict[str, Any]]
    pattern_mapping: Dict[str, Dict[str, Any]]
    audit_flags: List[str]
    report: Dict[str, Any]


@log_workflow_node("assessment", "perceive")
def _perceive_node(state: AssessmentState) -> AssessmentState:
    text_answers = state.get("text_answers")
    if isinstance(text_answers, dict):
        text_run_model = state.get("text_run_model")
        if not callable(text_run_model):
            raise ValueError("text assessment requires a Qwen text model runner")
        perception_result = PerceptionAgent().perceive_text(text_answers, text_run_model)
        state["perception_result"] = perception_result
        state["scores"] = perception_result.get("scores", {})
        payload = ReportAgent._extract_perception_payload(perception_result)
        state["evidence"] = payload.get("evidence", []) if isinstance(payload.get("evidence", []), list) else []
        state["pattern_mapping"] = ReportAgent._extract_pattern_mapping(perception_result)
        state["audit_flags"] = payload.get("audit_flags", []) if isinstance(payload.get("audit_flags", []), list) else []
        return state

    video_path = state.get("video_path")
    audio_path = state.get("audio_path")
    prompt_path = state.get("prompt_path")
    if not video_path or not audio_path or not prompt_path:
        raise ValueError("perceive node requires video_path, audio_path, and prompt_path")

    perception_result = PerceptionAgent(
        multimodal_service=state.get("multimodal_service")
    ).perceive(video_path, audio_path, prompt_path)
    state["perception_result"] = perception_result
    state["scores"] = perception_result.get("scores", {}) if isinstance(perception_result, dict) else {}
    payload = ReportAgent._extract_perception_payload(perception_result)
    state["evidence"] = payload.get("evidence", []) if isinstance(payload.get("evidence", []), list) else []
    state["pattern_mapping"] = ReportAgent._extract_pattern_mapping(perception_result)
    state["audit_flags"] = []
    if isinstance(payload.get("audit_flags"), list):
        state["audit_flags"] = payload["audit_flags"]
    return state


@log_workflow_node("assessment", "report")
def _report_node(state: AssessmentState) -> AssessmentState:
    perception_result = state.get("perception_result", {})
    if not isinstance(perception_result, dict) or not perception_result:
        raise ValueError("report node requires a non-empty perception_result")
    state["report"] = ReportAgent().generate_report(perception_result)
    return state


def build_assessment_graph() -> StateGraph:
    graph = StateGraph(AssessmentState)
    graph.add_node("perceive", _perceive_node)
    graph.add_node("report", _report_node)
    graph.add_edge(START, "perceive")
    graph.add_edge("perceive", "report")
    graph.add_edge("report", END)
    return graph


def run_assessment_pipeline(
    video_path: str,
    audio_path: str,
    prompt_path: str,
    multimodal_service: Any = None,
) -> Dict[str, Any]:
    log_workflow_event("assessment", "workflow_start", details={"mode": "multimodal"})
    manager = None
    if multimodal_service is None:
        from inference.services import ModelManager

        manager = ModelManager()
        multimodal_service = manager.multimodal_service()

    graph = build_assessment_graph().compile()
    try:
        result = graph.invoke({
            "video_path": video_path,
            "audio_path": audio_path,
            "prompt_path": prompt_path,
            "multimodal_service": multimodal_service,
        })
        log_workflow_event("assessment", "workflow_end", details={"result_keys": sorted(result.keys())})
        return result
    except Exception as exc:
        log_workflow_event(
            "assessment",
            "workflow_error",
            details={"error_type": type(exc).__name__, "error": str(exc)},
            level=logging.ERROR,
        )
        raise
    finally:
        if manager is not None:
            manager.close()


def run_text_assessment_pipeline(answers: Dict[str, Any], run_model: Any = None) -> Dict[str, Any]:
    log_workflow_event("assessment", "workflow_start", details={"mode": "text"})
    manager = None
    if run_model is None:
        from inference.services import ModelManager

        manager = ModelManager()
        run_model = manager.text_service().generate

    graph = build_assessment_graph().compile()
    try:
        result = graph.invoke({"text_answers": answers, "text_run_model": run_model})
        log_workflow_event("assessment", "workflow_end", details={"result_keys": sorted(result.keys())})
        return result
    except Exception as exc:
        log_workflow_event(
            "assessment",
            "workflow_error",
            details={"error_type": type(exc).__name__, "error": str(exc)},
            level=logging.ERROR,
        )
        raise
    finally:
        if manager is not None:
            manager.close()
