"""FastAPI entrypoint for the live conversation workflow."""

from threading import Lock
from contextlib import asynccontextmanager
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
        if key in {"reply", "raw_response", "perception_result", "scores", "report", "error"}
    }


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "activeConversationSessions": len(sessions)}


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
    return {"session_id": request.session_id, **_public_result(result)}


@app.post("/conversation/finish")
def finish_conversation(request: ConversationFinishRequest) -> dict[str, Any]:
    session = _get_session(request.session_id)
    result = _run(session, {"type": "perceive"})
    if result.get("error"):
        raise HTTPException(status_code=400, detail=result["error"])
    public_result = _public_result(result)
    sessions.pop(request.session_id, None)
    return {"session_id": request.session_id, **public_result}
