from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from inference.report_agent import ReportAgent
from inference.conversation_safety import is_restricted_topic, refusal_reply
from inference.system_logging import log_workflow_event, log_workflow_node


class ConversationState(TypedDict, total=False):
    conversation_agent: Any
    perception_agent: Any
    report_agent: Any
    message: Dict[str, Any]
    reply: str
    raw_response: str
    error: str
    perception_raw_response: str
    scores: Dict[str, Optional[int]]
    perception_result: Dict[str, Any]
    report: Dict[str, Any]
    workflow_step: Dict[str, int]
    citations: list[Dict[str, str]]
    blocked: bool


@log_workflow_node("conversation", "start")
def _start_node(state: ConversationState) -> ConversationState:
    message = state.get("message") or {}
    if message.get("type") != "start":
        return {}

    conversation_agent = state["conversation_agent"]
    greeting = conversation_agent.get_start_message() or "Hey, how are you doing today?"
    return {"reply": greeting, "raw_response": greeting}


@log_workflow_node("conversation", "converse")
def _converse_node(state: ConversationState) -> ConversationState:
    message = state.get("message") or {}
    if message.get("type") != "converse":
        return {}

    user_text = (message.get("text") or "").strip()
    if not user_text:
        return {"error": "Missing 'text' for type='converse'."}

    conversation_agent = state["conversation_agent"]
    history = conversation_agent.history
    if is_restricted_topic(
        user_text, conversation_agent._run_model, context=history, stage="input"
    ):
        reply = refusal_reply(user_text)
        return {"reply": reply, "raw_response": reply, "blocked": True}

    workflow_step = None
    if message.get("mode") == "Deep" and callable(
        getattr(conversation_agent, "generate_response_with_progress", None)
    ):
        reply, workflow_step, raw_response = conversation_agent.generate_response_with_progress(
            user_text,
            history=conversation_agent.history,
        )
    else:
        reply = conversation_agent.generate_response(user_text, history=conversation_agent.history)
        raw_response = reply
    result: ConversationState = {"reply": reply, "raw_response": raw_response}
    get_last_citations = getattr(conversation_agent, "get_last_citations", None)
    if callable(get_last_citations):
        citations = get_last_citations()
        if citations:
            result["citations"] = citations
    if is_restricted_topic(
        json.dumps(result, ensure_ascii=False),
        conversation_agent._run_model,
        context=[*history, (user_text, "")],
        stage="output",
    ):
        reply = refusal_reply(user_text)
        return {"reply": reply, "raw_response": reply, "blocked": True}

    conversation_agent.history.append((user_text, reply))
    if workflow_step is not None:
        result["workflow_step"] = workflow_step
    return result


@log_workflow_node("conversation", "perceive")
def _perceive_node(state: ConversationState) -> ConversationState:
    message = state.get("message") or {}
    if message.get("type") != "perceive":
        return {}

    conversation_agent = state["conversation_agent"]
    perception_agent = state["perception_agent"]

    perception = perception_agent.perceive_conversation(
        conversation_agent.history,
        conversation_agent._run_model,
    )
    result: ConversationState = {
        "reply": perception["raw_response"],
        "raw_response": perception["raw_response"],
    }
    perception_result = perception.get("model_response")
    if isinstance(perception_result, dict):
        result["perception_result"] = perception_result
    else:
        result["error"] = "Perception output was not valid structured JSON."
        result["perception_raw_response"] = perception.get("raw_response", "")
        return result
    scores = perception.get("scores")
    if isinstance(scores, dict):
        result["scores"] = scores
    return result


@log_workflow_node("conversation", "report")
def _report_node(state: ConversationState) -> ConversationState:
    perception_result = state.get("perception_result")
    if not isinstance(perception_result, dict):
        return {}

    report_input: Dict[str, Any] = {"model_response": perception_result}
    scores = state.get("scores")
    if isinstance(scores, dict):
        report_input["scores"] = scores
    return {"report": state["report_agent"].generate_report(report_input)}


def _message_route(state: ConversationState) -> str:
    message_type = (state.get("message") or {}).get("type")
    if message_type in {"start", "converse", "perceive"}:
        return message_type
    return "invalid"


def build_conversation_graph() -> StateGraph:
    graph = StateGraph(ConversationState)
    graph.add_node("start", _start_node)
    graph.add_node("converse", _converse_node)
    graph.add_node("perceive", _perceive_node)
    graph.add_node("report", _report_node)
    graph.add_conditional_edges(
        START,
        _message_route,
        {
            "start": "start",
            "converse": "converse",
            "perceive": "perceive",
            "invalid": END,
        },
    )
    graph.add_edge("start", END)
    graph.add_edge("converse", END)
    graph.add_edge("perceive", "report")
    graph.add_edge("report", END)
    return graph


def run_conversation_pipeline(
    conversation_agent: Any,
    perception_agent: Any,
    report_agent: Any,
    message: Dict[str, Any],
) -> Dict[str, Any]:
    log_workflow_event(
        "conversation",
        "workflow_start",
        details={"message_type": message.get("type", "unknown")},
    )
    try:
        result = build_conversation_graph().compile().invoke({
            "conversation_agent": conversation_agent,
            "perception_agent": perception_agent,
            "report_agent": report_agent,
            "message": message,
        })
    except Exception as exc:
        log_workflow_event(
            "conversation",
            "workflow_error",
            details={"error_type": type(exc).__name__, "error": str(exc)},
            level=logging.ERROR,
        )
        raise
    log_workflow_event(
        "conversation",
        "workflow_end",
        details={"result_keys": sorted(result.keys())},
    )
    return result