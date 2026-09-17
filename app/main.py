"""FastAPI entrypoint for the live conversation workflow."""

from threading import Lock
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from inference.conversation_agent import ConversationAgent
from inference.conversation_workflow import run_conversation_pipeline
from inference.perception_agent import PerceptionAgent
from inference.report_agent import ReportAgent

sessions: dict[str, dict[str, Any]] = {}
conversation_start_lock = Lock()
conversation_agent: ConversationAgent | None = None
latest_conversation_result: dict[str, Any] | None = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    global conversation_agent
    conversation_agent = ConversationAgent()
    yield
    conversation_agent = None


app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ConversationMessageRequest(BaseModel):
    session_id: str
    text: str


class ConversationFinishRequest(BaseModel):
    session_id: str


def _get_session(session_id: str) -> dict[str, Any]:
    session = sessions.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Conversation session not found")
    return session


def _run(session: dict[str, Any], message: dict[str, Any]) -> dict[str, Any]:
    return run_conversation_pipeline(
        conversation_agent=session["conversation_agent"],
        perception_agent=session["perception_agent"],
        report_agent=session["report_agent"],
        message=message,
    )


def _public_result(result: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in result.items()
        if key in {
            "reply",
            "raw_response",
            "perception_raw_response",
            "perception_result",
            "scores",
            "report",
            "error",
        }
    }


def _save_conversation_result(
    session_id: str,
    session: dict[str, Any],
    result: dict[str, Any],
) -> None:
    results_dir = Path(__file__).resolve().parents[1] / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    log_path = results_dir / f"{datetime.now(timezone.utc):%Y%m%d}.log"
    conversation_agent = session["conversation_agent"]
    entry = {
        "session_id": session_id,
        "timing": {
            "end_time": datetime.now(timezone.utc).isoformat(),
        },
        "conversation": [
            {"user": user_text, "reply": reply_text}
            for user_text, reply_text in conversation_agent.history
        ],
        "perception": result.get("perception_result"),
        "perception_raw_response": result.get("perception_raw_response"),
        "scores": result.get("scores", {}),
        "report": result.get("report"),
    }
    with log_path.open("a", encoding="utf-8") as log_file:
        log_file.write("=== FRONTEND CONVERSATION REPORT ===\n")
        json.dump(entry, log_file, ensure_ascii=False, indent=2)
        log_file.write("\n" + "=" * 80 + "\n\n")


def _save_conversation_turn(
    session_id: str,
    user_text: str,
    result: dict[str, Any],
) -> None:
    results_dir = Path(__file__).resolve().parents[1] / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    log_path = results_dir / "conversation.log"
    entry = {
        "session_id": session_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "user": user_text,
        "reply": result.get("reply"),
        "raw_response": result.get("raw_response"),
    }
    with log_path.open("a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _load_latest_saved_conversation_result() -> dict[str, Any] | None:
    results_dir = Path(__file__).resolve().parents[1] / "results"
    log_path = results_dir / f"{datetime.now(timezone.utc):%Y%m%d}.log"
    if not log_path.exists():
        return None

    marker = "=== FRONTEND CONVERSATION REPORT ===\n"
    blocks = log_path.read_text(encoding="utf-8").split(marker)
    for block in reversed(blocks[1:]):
        payload, _, _ = block.partition("\n================================================================================\n")
        try:
            result = json.loads(payload)
        except json.JSONDecodeError:
            continue
        if isinstance(result, dict) and isinstance(result.get("report"), dict):
            return result
    return None


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "activeConversationSessions": len(sessions)}


@app.get("/conversation/latest-report")
def latest_conversation_report() -> dict[str, Any]:
    result = latest_conversation_result or _load_latest_saved_conversation_result()
    if result is None:
        return {"report": None, "perception_result": None, "scores": {}}
    return result


@app.post("/conversation/start")
def start_conversation() -> dict[str, Any]:
    if conversation_agent is None:
        raise HTTPException(status_code=503, detail="Conversation model is still loading")

    with conversation_start_lock:
        if sessions:
            session_id, session = next(iter(sessions.items()))
        else:
            conversation_agent.history.clear()
            session = {
                "conversation_agent": conversation_agent,
                "perception_agent": PerceptionAgent(),
                "report_agent": ReportAgent(),
            }
            session_id = uuid4().hex
            sessions[session_id] = session

        return {"session_id": session_id, **_public_result(_run(session, {"type": "start"}))}


@app.post("/conversation/message")
def conversation_message(request: ConversationMessageRequest) -> dict[str, Any]:
    session = _get_session(request.session_id)
    result = _run(session, {"type": "converse", "text": request.text})
    if result.get("error"):
        raise HTTPException(status_code=400, detail=result["error"])
    public_result = _public_result(result)
    _save_conversation_turn(request.session_id, request.text, public_result)
    return {"session_id": request.session_id, **public_result}


@app.post("/conversation/finish")
def finish_conversation(request: ConversationFinishRequest) -> dict[str, Any]:
    global latest_conversation_result
    session = _get_session(request.session_id)
    result = _run(session, {"type": "perceive"})
    if result.get("error"):
        _save_conversation_result(request.session_id, session, _public_result(result))
        raise HTTPException(status_code=400, detail=result["error"])
    public_result = _public_result(result)
    _save_conversation_result(request.session_id, session, public_result)
    latest_conversation_result = {
        "session_id": request.session_id,
        **public_result,
    }
    sessions.pop(request.session_id, None)
    return {"session_id": request.session_id, **public_result}
