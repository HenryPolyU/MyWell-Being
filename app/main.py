"""FastAPI entrypoint for the live conversation workflow."""

import logging
import os
import shutil
import subprocess
import tempfile
from threading import Lock
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_engine
from app.models import Report, User, WellbeingSession
from app.persistence import MediaSource, persist_wellbeing_result
from inference.conversation_agent import ConversationAgent
from inference.conversation_workflow import run_conversation_pipeline
from inference.perception_agent import PerceptionAgent
from inference.report_agent import ReportAgent
from inference.assessment_workflow import run_assessment_pipeline, run_text_assessment_pipeline
from inference.services import ModelManager
from inference.survey_agent import SurveyAgent
from inference.system_logging import SYSTEM_LOG_PATH

def _configure_logger() -> logging.Logger:
    SYSTEM_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("mywellbeing")
    logger.setLevel(logging.INFO)
    logger.propagate = True

    if not logger.handlers:
        formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)

        file_handler = logging.FileHandler(SYSTEM_LOG_PATH, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


logger = _configure_logger()

sessions: dict[str, dict[str, Any]] = {}
conversation_start_lock = Lock()
conversation_agent: ConversationAgent | None = None
survey_agent: SurveyAgent | None = None
model_manager: ModelManager | None = None
latest_conversation_result: dict[str, Any] | None = None
latest_assessment_session: dict[str, Any] | None = None
MAX_ASSESSMENT_UPLOAD_BYTES = 250 * 1024 * 1024


@asynccontextmanager
async def lifespan(_: FastAPI):
    global conversation_agent, survey_agent, model_manager
    model_manager = ModelManager()
    text_service = model_manager.text_service()
    conversation_agent = ConversationAgent(text_service=text_service)
    survey_agent = SurveyAgent(text_service=text_service)
    yield
    model_manager.close()
    model_manager = None
    conversation_agent = None
    survey_agent = None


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


class ConversationStartRequest(BaseModel):
    mode: str = "Shallow"


class AssessmentAnswersRequest(BaseModel):
    situation: str = ""
    feeling: str = ""
    meaning: str = ""
    response: str = ""
    selfQuestion: str = ""
    freeReflection: str = ""


class AssessmentRequest(BaseModel):
    answers: AssessmentAnswersRequest


class SurveyTestInput(BaseModel):
    id: int | str
    input: str


class SurveyRoutingRequest(BaseModel):
    version: str | None = None
    description: str | None = None
    test_inputs: list[SurveyTestInput]


def _get_session(session_id: str) -> dict[str, Any]:
    session = sessions.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Conversation session not found")
    return session


def _get_development_test_user_id() -> UUID | None:
    email = os.environ.get("DEV_TEST_USER_EMAIL", "").strip().casefold()
    if not email:
        return None
    if os.environ.get("APP_ENV") != "development":
        raise HTTPException(status_code=503, detail="Development test identity is disabled")

    try:
        with Session(get_engine()) as database:
            user = database.scalar(select(User).where(func.lower(User.email) == email))
    except (RuntimeError, SQLAlchemyError) as error:
        logger.exception("development test user lookup failed")
        raise HTTPException(status_code=503, detail="Test user database is unavailable") from error

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=503,
            detail="Run 'python -m app.seed_test_user' to create the development test user",
        )
    return user.id


def _persist_conversation_start(session_id: str, user_id: UUID | None) -> None:
    if user_id is None:
        return
    try:
        with Session(get_engine()) as database:
            database.add(WellbeingSession(
                id=UUID(session_id), user_id=user_id, session_type="conversation", conversation=[]
            ))
            database.commit()
    except SQLAlchemyError as error:
        logger.exception("failed to persist conversation session=%s", session_id)
        raise HTTPException(status_code=503, detail="Unable to save conversation session") from error


def _persist_conversation_turn(
    session_id: str,
    session: dict[str, Any],
    user_text: str,
    reply: str | None,
) -> None:
    user_id = session.get("user_id")
    if user_id is None:
        return
    try:
        with Session(get_engine()) as database:
            database_row = database.get(WellbeingSession, UUID(session_id))
            if database_row is None or database_row.user_id != user_id:
                raise HTTPException(status_code=404, detail="Conversation session not found")
            database_row.conversation.append({"user": user_text, "reply": reply or ""})
            database.commit()
    except SQLAlchemyError as error:
        logger.exception("failed to persist conversation turn session=%s", session_id)
        raise HTTPException(status_code=503, detail="Unable to save conversation turn") from error


def _persist_conversation_report(
    session_id: str,
    session: dict[str, Any],
    result: dict[str, Any],
) -> None:
    user_id = session.get("user_id")
    if user_id is None:
        return
    try:
        with Session(get_engine()) as database:
            database_row = database.get(WellbeingSession, UUID(session_id))
            if database_row is None or database_row.user_id != user_id:
                raise HTTPException(status_code=404, detail="Conversation session not found")
            database_row.completed_at = datetime.now(timezone.utc)
            database.add(Report(
                session_id=UUID(session_id),
                user_id=user_id,
                content={
                    key: result[key]
                    for key in ("report", "scores", "perception_result")
                    if key in result
                },
            ))
            database.commit()
    except SQLAlchemyError as error:
        logger.exception("failed to persist conversation report session=%s", session_id)
        raise HTTPException(status_code=503, detail="Unable to save conversation report") from error


def _persist_mode_result(
    *,
    user_id: UUID | None,
    session_id: UUID,
    session_type: str,
    input_data: dict[str, Any],
    result_data: dict[str, Any],
    report_content: dict[str, Any] | None = None,
    media_sources: tuple[MediaSource, ...] = (),
) -> None:
    if user_id is None:
        return
    try:
        persist_wellbeing_result(
            session_id=session_id,
            user_id=user_id,
            session_type=session_type,
            input_data=input_data,
            result_data=result_data,
            report_content=report_content,
            media_sources=media_sources,
        )
    except Exception as error:
        logger.exception("failed to persist %s session=%s", session_type, session_id)
        raise HTTPException(status_code=503, detail="Unable to save assessment data") from error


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
            "workflow_step",
        }
    }


def _write_daily_result_snapshot(label: str, payload: dict[str, Any]) -> None:
    results_dir = Path(__file__).resolve().parents[1] / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    log_path = results_dir / f"{datetime.now(timezone.utc):%Y%m%d}.log"
    with log_path.open("a", encoding="utf-8") as log_file:
        log_file.write(f"=== {label} ===\n")
        json.dump(payload, log_file, ensure_ascii=False, indent=2)
        log_file.write("\n" + "=" * 80 + "\n\n")


def _save_conversation_result(
    session_id: str,
    session: dict[str, Any],
    result: dict[str, Any],
) -> None:
    results_dir = Path(__file__).resolve().parents[1] / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    log_path = results_dir / f"{datetime.now(timezone.utc):%Y%m%d}.log"
    conversation_agent = session["conversation_agent"]
    perception_result = result.get("perception_result")
    perception_payload = ReportAgent._extract_perception_payload(
        {"model_response": perception_result}
    )
    entry = {
        "session_id": session_id,
        "session_type": "conversation",
        "timing": {
            "end_time": datetime.now(timezone.utc).isoformat(),
        },
        "conversation": [
            {"user": user_text, "reply": reply_text}
            for user_text, reply_text in conversation_agent.history
        ],
        "perception_result": perception_result,
        "perception_raw_response": result.get("perception_raw_response"),
        "scores": result.get("scores", {}),
        "evidence": perception_payload.get("evidence", []),
        "pattern_mapping": perception_payload.get("pattern_mapping", {}),
        "audit_flags": perception_payload.get("audit_flags", []),
        "report": result.get("report"),
    }
    with log_path.open("a", encoding="utf-8") as log_file:
        log_file.write("=== CONVERSATION RESULT ===\n")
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

    text = log_path.read_text(encoding="utf-8")
    for marker in ("=== CONVERSATION RESULT ===\n", "=== FRONTEND CONVERSATION REPORT ===\n"):
        blocks = text.split(marker)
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


@app.post("/survey/routing")
def route_survey(request: SurveyRoutingRequest) -> dict[str, Any]:
    if survey_agent is None:
        raise HTTPException(status_code=503, detail="Survey agent is still loading")

    try:
        result = survey_agent.route_from_payload(request.model_dump())
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    result["input_payload"] = request.model_dump()
    user_id = _get_development_test_user_id()
    _persist_mode_result(
        user_id=user_id,
        session_id=uuid4(),
        session_type="survey_routing",
        input_data=request.model_dump(),
        result_data={key: value for key, value in result.items() if key != "input_payload"},
    )
    if user_id is None:
        results_dir = Path(__file__).resolve().parents[1] / "results"
        survey_agent.save_routing_log(result, results_dir=str(results_dir))

    return {"source": "backend", "routing": result["routing"]}


@app.get("/conversation/latest-report")
def latest_conversation_report() -> dict[str, Any]:
    user_id = _get_development_test_user_id()
    if user_id is not None:
        try:
            with Session(get_engine()) as database:
                saved_report = database.scalar(
                    select(Report)
                    .join(WellbeingSession, Report.session_id == WellbeingSession.id)
                    .where(
                        WellbeingSession.user_id == user_id,
                        WellbeingSession.session_type == "conversation",
                    )
                    .order_by(Report.created_at.desc())
                    .limit(1)
                )
        except SQLAlchemyError as error:
            logger.exception("failed to load latest conversation report")
            raise HTTPException(status_code=503, detail="Unable to load saved report") from error
        if saved_report is None:
            return {"report": None, "perception_result": None, "scores": {}}
        return {"session_id": str(saved_report.session_id), **saved_report.content}

    result = latest_conversation_result or _load_latest_saved_conversation_result()
    if result is None:
        return {"report": None, "perception_result": None, "scores": {}}
    return result


@app.post("/assessment")
def submit_assessment(request: AssessmentRequest) -> dict[str, Any]:
    global latest_assessment_session

    logger.info("assessment request received")

    if conversation_agent is None:
        logger.warning("assessment rejected because text model is still loading")
        raise HTTPException(status_code=503, detail="Text model is still loading")

    answers = request.answers.model_dump()
    logger.info("assessment payload keys=%s", list(answers.keys()))
    if not any(value.strip() for value in answers.values()):
        logger.warning("assessment rejected because all fields were empty")
        raise HTTPException(status_code=422, detail="At least one assessment answer is required")
    user_id = _get_development_test_user_id()

    logger.info("starting assessment workflow")
    workflow_result = run_text_assessment_pipeline(answers, conversation_agent._run_model)
    logger.info("assessment workflow completed with keys=%s", sorted(workflow_result.keys()))
    backend_report = workflow_result["report"]
    session_id = uuid4()
    session = {
        "id": str(session_id),
        "sessionType": "text_assessment",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "userReflection": " ".join(value.strip() for value in answers.values() if value.strip()),
        "assessmentAnswers": answers,
        "observableCues": {"modality": "text"},
        "assessmentReport": backend_report,
        "companionMessages": [],
        "safetyStatus": {"isRisk": False, "matchedTerms": [], "message": "No safety flag detected."},
    }
    latest_assessment_session = session
    logger.info("assessment session saved: session_id=%s", session["id"])
    daily_snapshot = {
        "source": "backend",
        "session": session,
        "report": backend_report,
        "safety": session["safetyStatus"],
    }
    assessment_log_snapshot = {
        "source": "backend",
        "session_id": session["id"],
        "session_type": session["sessionType"],
        "timestamp": session["timestamp"],
        "answers": answers,
        "perception_result": workflow_result.get("perception_result"),
        "scores": workflow_result.get("scores", {}),
        "evidence": workflow_result.get("evidence", []),
        "pattern_mapping": workflow_result.get("pattern_mapping", {}),
        "audit_flags": workflow_result.get("audit_flags", []),
        "report": backend_report,
        "safety": session["safetyStatus"],
    }
    _persist_mode_result(
        user_id=user_id,
        session_id=session_id,
        session_type=session["sessionType"],
        input_data={"answers": answers},
        result_data={"session": session},
        report_content={
            "report": backend_report,
            "scores": workflow_result.get("scores", {}),
            "perception_result": workflow_result.get("perception_result"),
        },
    )
    if user_id is None:
        _write_daily_result_snapshot("ASSESSMENT RESULT", assessment_log_snapshot)
    return daily_snapshot


def _upload_suffix(upload: UploadFile, media_kind: str) -> str:
    media_type = (upload.content_type or "").split(";", maxsplit=1)[0].lower()
    extensions = {
        "video": {"video/webm": ".webm", "video/mp4": ".mp4"},
        "audio": {
            "audio/webm": ".webm",
            "audio/mp4": ".mp4",
            "audio/ogg": ".ogg",
            "audio/wav": ".wav",
            "audio/x-wav": ".wav",
        },
    }
    suffix = extensions[media_kind].get(media_type)
    if suffix is None:
        raise HTTPException(status_code=415, detail=f"Unsupported {media_kind} format")
    return suffix


def _save_assessment_upload(upload: UploadFile, destination: Path) -> None:
    total_bytes = 0
    with destination.open("wb") as output:
        while chunk := upload.file.read(1024 * 1024):
            total_bytes += len(chunk)
            if total_bytes > MAX_ASSESSMENT_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail="Recording exceeds the 250 MB upload limit")
            output.write(chunk)


def _convert_assessment_audio(source: Path, destination: Path) -> None:
    if shutil.which("ffmpeg") is None:
        raise HTTPException(status_code=503, detail="ffmpeg is required to process recorded audio")

    try:
        result = subprocess.run(
            [
                "ffmpeg", "-nostdin", "-y", "-i", str(source), "-vn", "-t", "300",
                "-ac", "1", "-ar", "16000", "-f", "wav", str(destination),
            ],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise HTTPException(status_code=422, detail="Audio conversion timed out") from error

    if result.returncode != 0 or not destination.is_file() or destination.stat().st_size == 0:
        logger.warning("recorded audio conversion failed: %s", result.stderr[-1000:])
        raise HTTPException(status_code=422, detail="Unable to decode the recorded audio")


def _convert_assessment_video(source: Path, destination: Path) -> None:
    if shutil.which("ffmpeg") is None:
        raise HTTPException(status_code=503, detail="ffmpeg is required to process recorded video")

    try:
        result = subprocess.run(
            [
                "ffmpeg", "-nostdin", "-y", "-i", str(source), "-map", "0:v:0", "-an",
                "-t", "300", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(destination),
            ],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise HTTPException(status_code=422, detail="Video conversion timed out") from error

    if result.returncode != 0 or not destination.is_file() or destination.stat().st_size == 0:
        logger.warning("recorded video conversion failed: %s", result.stderr[-1000:])
        raise HTTPException(status_code=422, detail="Unable to decode the recorded video")


@app.post("/assessment/video")
def submit_video_assessment(
    video: UploadFile = File(...),
    audio: UploadFile = File(...),
) -> dict[str, Any]:
    global latest_assessment_session

    if model_manager is None:
        raise HTTPException(status_code=503, detail="Multimodal model manager is still loading")

    user_id = _get_development_test_user_id()
    video_suffix = _upload_suffix(video, "video")
    audio_suffix = _upload_suffix(audio, "audio")
    prompt_path = Path(__file__).resolve().parents[1] / "prompts" / "perception_prompts.txt"
    session_id = uuid4()

    with tempfile.TemporaryDirectory(prefix="mywellbeing-assessment-") as temp_dir:
        temp_path = Path(temp_dir)
        video_path = temp_path / f"recording{video_suffix}"
        normalized_video_path = temp_path / "recording.mp4"
        audio_source_path = temp_path / f"recording-audio{audio_suffix}"
        audio_path = temp_path / "recording-audio.wav"
        _save_assessment_upload(video, video_path)
        _save_assessment_upload(audio, audio_source_path)
        if video_path.stat().st_size == 0 or audio_source_path.stat().st_size == 0:
            raise HTTPException(status_code=422, detail="Video and audio recordings must not be empty")
        _convert_assessment_video(video_path, normalized_video_path)
        _convert_assessment_audio(audio_source_path, audio_path)

        workflow_result = run_assessment_pipeline(
            str(normalized_video_path),
            str(audio_path),
            str(prompt_path),
            multimodal_service=model_manager.multimodal_service(),
        )
        answers = AssessmentAnswersRequest().model_dump()
        backend_report = workflow_result["report"]
        safety_status = {"isRisk": False, "matchedTerms": [], "message": "No safety flag detected."}
        session = {
            "id": str(session_id),
            "sessionType": "multimodal_assessment",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "userReflection": "Recorded video reflection",
            "assessmentAnswers": answers,
            "observableCues": {"modality": "video"},
            "assessmentReport": backend_report,
            "companionMessages": [],
            "safetyStatus": safety_status,
        }
        response = {
            "source": "backend",
            "session": session,
            "report": backend_report,
            "safety": safety_status,
        }
        _persist_mode_result(
            user_id=user_id,
            session_id=session_id,
            session_type=session["sessionType"],
            input_data={"answers": answers},
            result_data={"session": session},
            report_content={
                "report": backend_report,
                "scores": workflow_result.get("scores", {}),
                "perception_result": workflow_result.get("perception_result"),
            },
            media_sources=(
                (
                    "source_video",
                    video_path,
                    (video.content_type or "video/unknown").split(";", maxsplit=1)[0].lower(),
                    video_suffix,
                ),
                (
                    "source_audio",
                    audio_source_path,
                    (audio.content_type or "audio/unknown").split(";", maxsplit=1)[0].lower(),
                    audio_suffix,
                ),
            ),
        )

    latest_assessment_session = session
    if user_id is None:
        _write_daily_result_snapshot("MULTIMODAL ASSESSMENT RESULT", {
            **response,
            "perception_result": workflow_result.get("perception_result"),
            "scores": workflow_result.get("scores", {}),
            "evidence": workflow_result.get("evidence", []),
            "pattern_mapping": workflow_result.get("pattern_mapping", {}),
            "audit_flags": workflow_result.get("audit_flags", []),
        })
    return response


@app.post("/assessment/voice")
def submit_voice_assessment(audio: UploadFile = File(...)) -> dict[str, Any]:
    global latest_assessment_session

    if model_manager is None:
        raise HTTPException(status_code=503, detail="Multimodal model manager is still loading")

    user_id = _get_development_test_user_id()
    audio_suffix = _upload_suffix(audio, "audio")
    prompt_path = Path(__file__).resolve().parents[1] / "prompts" / "perception_prompts.txt"
    session_id = uuid4()
    with tempfile.TemporaryDirectory(prefix="mywellbeing-voice-assessment-") as temp_dir:
        temp_path = Path(temp_dir)
        audio_source_path = temp_path / f"recording-audio{audio_suffix}"
        audio_path = temp_path / "recording-audio.wav"
        _save_assessment_upload(audio, audio_source_path)
        if audio_source_path.stat().st_size == 0:
            raise HTTPException(status_code=422, detail="Voice recording must not be empty")
        _convert_assessment_audio(audio_source_path, audio_path)
        workflow_result = run_assessment_pipeline(
            None,
            str(audio_path),
            str(prompt_path),
            multimodal_service=model_manager.multimodal_service(),
        )
        answers = AssessmentAnswersRequest().model_dump()
        backend_report = workflow_result["report"]
        safety_status = {"isRisk": False, "matchedTerms": [], "message": "No safety flag detected."}
        session = {
            "id": str(session_id),
            "sessionType": "voice_assessment",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "userReflection": "Recorded voice reflection",
            "assessmentAnswers": answers,
            "observableCues": {"modality": "voice"},
            "assessmentReport": backend_report,
            "companionMessages": [],
            "safetyStatus": safety_status,
        }
        response = {
            "source": "backend",
            "session": session,
            "report": backend_report,
            "safety": safety_status,
        }
        _persist_mode_result(
            user_id=user_id,
            session_id=session_id,
            session_type=session["sessionType"],
            input_data={"answers": answers},
            result_data={"session": session},
            report_content={
                "report": backend_report,
                "scores": workflow_result.get("scores", {}),
                "perception_result": workflow_result.get("perception_result"),
            },
            media_sources=(
                (
                    "source_voice",
                    audio_source_path,
                    (audio.content_type or "audio/unknown").split(";", maxsplit=1)[0].lower(),
                    audio_suffix,
                ),
            ),
        )

    latest_assessment_session = session
    if user_id is None:
        _write_daily_result_snapshot("VOICE ASSESSMENT RESULT", {
            **response,
            "perception_result": workflow_result.get("perception_result"),
            "scores": workflow_result.get("scores", {}),
            "evidence": workflow_result.get("evidence", []),
            "pattern_mapping": workflow_result.get("pattern_mapping", {}),
            "audit_flags": workflow_result.get("audit_flags", []),
        })
    return response


@app.get("/sessions/latest")
def latest_session() -> dict[str, Any]:
    user_id = _get_development_test_user_id()
    if user_id is not None:
        try:
            with Session(get_engine()) as database:
                saved_session = database.scalar(
                    select(WellbeingSession)
                    .where(
                        WellbeingSession.user_id == user_id,
                        WellbeingSession.session_type.in_(
                            ("text_assessment", "multimodal_assessment", "voice_assessment")
                        ),
                    )
                    .order_by(WellbeingSession.created_at.desc())
                    .limit(1)
                )
        except SQLAlchemyError as error:
            logger.exception("failed to load latest assessment session")
            raise HTTPException(status_code=503, detail="Unable to load saved assessment") from error
        if saved_session is not None:
            return {"source": "backend", "session": saved_session.result_data.get("session")}
    return {"source": "backend", "session": latest_assessment_session}


@app.post("/conversation/start")
def start_conversation(request: ConversationStartRequest) -> dict[str, Any]:
    logger.info("conversation start requested")
    if conversation_agent is None:
        logger.warning("conversation start rejected because model is still loading")
        raise HTTPException(status_code=503, detail="Conversation model is still loading")

    prompt_files = {
        "Shallow": "shallow_prompts.txt",
        "Deep": "deep_prompts_cbt.txt",
    }
    prompt_filename = prompt_files.get(request.mode)
    if prompt_filename is None:
        raise HTTPException(status_code=422, detail="Mode must be 'Shallow' or 'Deep'")
    user_id = _get_development_test_user_id()

    with conversation_start_lock:
        prompt_path = Path(__file__).resolve().parents[1] / "prompts" / prompt_filename
        session_conversation_agent = ConversationAgent(
            text_service=conversation_agent.text_service,
            prompt_file=str(prompt_path),
        )
        session = {
            "conversation_agent": session_conversation_agent,
            "perception_agent": PerceptionAgent(
                multimodal_service=model_manager.multimodal_service()
                if model_manager is not None
                else None
            ),
            "report_agent": ReportAgent(),
            "mode": request.mode,
            "user_id": user_id,
        }
        session_id = str(uuid4())
        sessions[session_id] = session
        logger.info(
            "created %s conversation session %s with prompt %s",
            request.mode,
            session_id,
            prompt_filename,
        )

        result = _run(session, {"type": "start"})
        try:
            _persist_conversation_start(session_id, user_id)
        except HTTPException:
            sessions.pop(session_id, None)
            raise
        logger.info("conversation start result keys=%s", sorted(result.keys()))
        return {"session_id": session_id, **_public_result(result)}


@app.post("/conversation/message")
def conversation_message(request: ConversationMessageRequest) -> dict[str, Any]:
    logger.info("conversation message received for session=%s", request.session_id)
    session = _get_session(request.session_id)
    result = _run(session, {
        "type": "converse",
        "text": request.text,
        "mode": session.get("mode", "Shallow"),
    })
    if result.get("error"):
        logger.warning("conversation message failed for session=%s: %s", request.session_id, result["error"])
        raise HTTPException(status_code=400, detail=result["error"])
    workflow_step = result.get("workflow_step")
    if session.get("mode") == "Deep" and isinstance(workflow_step, dict):
        phase = workflow_step.get("phase")
        reported_question_number = workflow_step.get("question_number")
        if isinstance(phase, int) and isinstance(reported_question_number, int):
            previous_step = session.get("workflow_step")
            if isinstance(previous_step, dict) and phase == previous_step.get("phase"):
                question_number = previous_step["question_number"] + 1
            else:
                question_number = 1
            if question_number != reported_question_number:
                logger.warning(
                    "normalizing Deep progress for session=%s: phase=%s model_q=%s expected_q=%s",
                    request.session_id,
                    phase,
                    reported_question_number,
                    question_number,
                )
            workflow_step = {"phase": phase, "question_number": question_number}
            session["workflow_step"] = workflow_step
            result["workflow_step"] = workflow_step
    public_result = _public_result(result)
    _persist_conversation_turn(request.session_id, session, request.text, public_result.get("reply"))
    if session.get("user_id") is None:
        _save_conversation_turn(request.session_id, request.text, public_result)
    logger.info("conversation message processed for session=%s", request.session_id)
    return {"session_id": request.session_id, **public_result}


@app.post("/conversation/finish")
def finish_conversation(request: ConversationFinishRequest) -> dict[str, Any]:
    global latest_conversation_result
    logger.info("conversation finish requested for session=%s", request.session_id)
    session = _get_session(request.session_id)
    result = _run(session, {"type": "perceive"})
    if result.get("error"):
        logger.warning("conversation finish failed for session=%s: %s", request.session_id, result["error"])
        if session.get("user_id") is None:
            _save_conversation_result(request.session_id, session, _public_result(result))
        raise HTTPException(status_code=400, detail=result["error"])
    public_result = _public_result(result)
    _persist_conversation_report(request.session_id, session, public_result)
    if session.get("user_id") is None:
        _save_conversation_result(request.session_id, session, public_result)
    latest_conversation_result = {
        "session_id": request.session_id,
        **public_result,
    }
    sessions.pop(request.session_id, None)
    logger.info("conversation session closed and saved: %s", request.session_id)
    return {"session_id": request.session_id, **public_result}
