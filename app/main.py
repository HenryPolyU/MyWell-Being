"""FastAPI entrypoint for the live conversation workflow."""

import logging
import shutil
import subprocess
import tempfile
from threading import Lock
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import (
    allowed_origins,
    authenticate_user,
    clear_auth_cookie,
    create_auth_session,
    get_authenticated_user,
    get_password_change_user,
    revoke_auth_session,
    verify_browser_origin,
)
from app.account import router as account_router
from app.admin import router as admin_router
from app.capacity import admit_ai_work, get_ai_capacity
from app.database import get_engine
from app.models import EmotionEntry, Report, User, WellbeingSession
from app.persistence import MediaSource, persist_wellbeing_result
from inference.conversation_agent import ConversationAgent
from inference.conversation_safety import ConversationSafetyUnavailable, WITHHELD_MESSAGE
from inference.conversation_workflow import run_conversation_pipeline
from inference.knowledge_base import PolyUResourceRetriever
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
sessions_lock = Lock()
conversation_agent: ConversationAgent | None = None
survey_agent: SurveyAgent | None = None
model_manager: ModelManager | None = None
polyu_resource_retriever: PolyUResourceRetriever | None = None
MAX_ASSESSMENT_UPLOAD_BYTES = 250 * 1024 * 1024


@asynccontextmanager
async def lifespan(_: FastAPI):
    global conversation_agent, polyu_resource_retriever, survey_agent, model_manager
    get_ai_capacity()
    polyu_resource_retriever = PolyUResourceRetriever()
    model_manager = ModelManager()
    conversation_agent = ConversationAgent(
        text_service=model_manager.conversation_text_service()
    )
    survey_agent = SurveyAgent(text_service=model_manager.survey_text_service())
    yield
    model_manager.close()
    model_manager = None
    conversation_agent = None
    survey_agent = None
    polyu_resource_retriever = None


app = FastAPI(lifespan=lifespan)
app.include_router(account_router)
app.include_router(admin_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(allowed_origins()),
    allow_credentials=True,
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


class EmotionEntryRequest(BaseModel):
    date: str  # ISO format date string
    emotion: str
    intensity: int = 5  # 1-10 scale
    notes: str | None = None
    tags: list[str] = []


class EmotionEntryResponse(BaseModel):
    id: str
    date: str
    emotion: str
    intensity: int
    notes: str | None
    tags: list[str]
    created_at: str
    updated_at: str


class EmotionStatsResponse(BaseModel):
    total_entries: int
    average_intensity: float
    emotion_distribution: dict[str, int]
    recent_entries: list[EmotionEntryResponse]


class LoginRequest(BaseModel):
    email: str
    password: str


@contextmanager
def _locked_session(session_id: str, user_id: UUID) -> Generator[dict[str, Any], None, None]:
    with sessions_lock:
        session = sessions.get(session_id)
        if session is None or session.get("user_id") != user_id:
            raise HTTPException(status_code=404, detail="Conversation session not found")
        lock = session.setdefault("_lock", Lock())
    with lock:
        with sessions_lock:
            if sessions.get(session_id) is not session:
                raise HTTPException(status_code=404, detail="Conversation session not found")
        yield session


def _persist_conversation_start(session_id: str, user_id: UUID) -> None:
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
    user_id = session["user_id"]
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
    user_id = session["user_id"]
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
    user_id: UUID,
    session_id: UUID,
    session_type: str,
    input_data: dict[str, Any],
    result_data: dict[str, Any],
    report_content: dict[str, Any] | None = None,
    media_sources: tuple[MediaSource, ...] = (),
) -> None:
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
            "citations",
            "blocked",
        }
    }


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "activeConversationSessions": len(sessions)}


@app.post("/auth/login")
def login(request: LoginRequest, http_request: Request, response: Response) -> dict[str, Any]:
    verify_browser_origin(http_request)
    try:
        user = authenticate_user(request.email, request.password)
    except SQLAlchemyError as error:
        logger.exception("login database lookup failed")
        raise HTTPException(status_code=503, detail="Authentication service unavailable") from error
    if user is None:
        raise HTTPException(status_code=401, detail="Email or password is incorrect")

    try:
        create_auth_session(user.id, response, expected_password_hash=user.password_hash)
    except SQLAlchemyError as error:
        logger.exception("login session creation failed")
        raise HTTPException(status_code=503, detail="Authentication service unavailable") from error
    response.headers["Cache-Control"] = "no-store"
    return {
        "id": str(user.id), "email": user.email,
        "must_change_password": user.must_change_password, "is_admin": user.is_admin,
    }


@app.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(http_request: Request, response: Response) -> Response:
    verify_browser_origin(http_request)
    try:
        revoke_auth_session(http_request)
    except SQLAlchemyError as error:
        logger.exception("logout session revocation failed")
        raise HTTPException(status_code=503, detail="Authentication service unavailable") from error
    clear_auth_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@app.get("/auth/me")
def auth_me(
    response: Response, user: User = Depends(get_password_change_user)
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    return {
        "id": str(user.id), "email": user.email,
        "must_change_password": user.must_change_password, "is_admin": user.is_admin,
    }


@app.post("/survey/routing")
def route_survey(
    request: SurveyRoutingRequest,
    user: User = Depends(get_authenticated_user),
    _capacity: None = Depends(admit_ai_work),
) -> dict[str, Any]:
    if survey_agent is None:
        raise HTTPException(status_code=503, detail="Survey agent is still loading")

    try:
        result = survey_agent.route_from_payload(request.model_dump())
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    result["input_payload"] = request.model_dump()
    _persist_mode_result(
        user_id=user.id,
        session_id=uuid4(),
        session_type="survey_routing",
        input_data=request.model_dump(),
        result_data={key: value for key, value in result.items() if key != "input_payload"},
    )
    return {"source": "backend", "routing": result["routing"]}


@app.post("/emotions")
def create_emotion_entry(
    request: EmotionEntryRequest,
    user: User = Depends(get_authenticated_user),
) -> EmotionEntryResponse:
    """Create or update an emotion entry for a specific date."""
    try:
        entry_date = datetime.strptime(request.date, "%Y-%m-%d")
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Invalid date format. Use ISO format (YYYY-MM-DD)") from error
    
    if not 1 <= request.intensity <= 10:
        raise HTTPException(status_code=422, detail="Intensity must be between 1 and 10")
    
    if not request.emotion.strip():
        raise HTTPException(status_code=422, detail="Emotion is required")
    
    try:
        engine = get_engine()
        insert = postgresql_insert if engine.dialect.name == "postgresql" else sqlite_insert
        with Session(engine) as database:
            statement = insert(EmotionEntry).values(
                user_id=user.id,
                date=entry_date,
                emotion=request.emotion.strip(),
                intensity=request.intensity,
                notes=request.notes,
                tags=request.tags,
            )
            statement = statement.on_conflict_do_update(
                index_elements=[EmotionEntry.user_id, EmotionEntry.date],
                set_={
                    "emotion": request.emotion.strip(),
                    "intensity": request.intensity,
                    "notes": request.notes,
                    "tags": request.tags,
                    "updated_at": datetime.now(timezone.utc),
                },
            ).returning(EmotionEntry)
            entry = database.scalars(statement).one()
            database.commit()
            database.refresh(entry)

            return EmotionEntryResponse(
                id=str(entry.id),
                date=entry.date.isoformat(),
                emotion=entry.emotion,
                intensity=entry.intensity,
                notes=entry.notes,
                tags=entry.tags,
                created_at=entry.created_at.isoformat(),
                updated_at=entry.updated_at.isoformat()
            )
    except SQLAlchemyError as error:
        logger.exception("failed to create/update emotion entry")
        raise HTTPException(status_code=503, detail="Unable to save emotion entry") from error


@app.get("/emotions")
def get_emotion_entries(
    user: User = Depends(get_authenticated_user),
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 100,
) -> list[EmotionEntryResponse]:
    """Get emotion entries for the user, optionally filtered by date range."""
    try:
        with Session(get_engine()) as database:
            query = select(EmotionEntry).where(EmotionEntry.user_id == user.id)
            
            if start_date:
                try:
                    start = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
                    query = query.where(EmotionEntry.date >= start)
                except ValueError:
                    raise HTTPException(status_code=422, detail="Invalid start_date format")
            
            if end_date:
                try:
                    end = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
                    query = query.where(EmotionEntry.date <= end)
                except ValueError:
                    raise HTTPException(status_code=422, detail="Invalid end_date format")
            
            query = query.order_by(EmotionEntry.date.desc()).limit(limit)
            entries = database.scalars(query).all()
            
            return [
                EmotionEntryResponse(
                    id=str(entry.id),
                    date=entry.date.isoformat(),
                    emotion=entry.emotion,
                    intensity=entry.intensity,
                    notes=entry.notes,
                    tags=entry.tags,
                    created_at=entry.created_at.isoformat(),
                    updated_at=entry.updated_at.isoformat()
                )
                for entry in entries
            ]
    except SQLAlchemyError as error:
        logger.exception("failed to load emotion entries")
        raise HTTPException(status_code=503, detail="Unable to load emotion entries") from error


@app.get("/emotions/stats")
def get_emotion_stats(
    user: User = Depends(get_authenticated_user),
    days: int = 30,
) -> EmotionStatsResponse:
    """Get emotion statistics for the user over the specified number of days."""
    from datetime import timedelta
    
    cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)
    
    try:
        with Session(get_engine()) as database:
            entries = database.scalars(
                select(EmotionEntry)
                .where(EmotionEntry.user_id == user.id)
                .where(EmotionEntry.date >= cutoff_date)
                .order_by(EmotionEntry.date.desc())
            ).all()
            
            if not entries:
                return EmotionStatsResponse(
                    total_entries=0,
                    average_intensity=0.0,
                    emotion_distribution={},
                    recent_entries=[]
                )
            
            total_entries = len(entries)
            average_intensity = sum(e.intensity for e in entries) / total_entries
            
            emotion_distribution = {}
            for entry in entries:
                emotion_distribution[entry.emotion] = emotion_distribution.get(entry.emotion, 0) + 1
            
            recent_entries = [
                EmotionEntryResponse(
                    id=str(entry.id),
                    date=entry.date.isoformat(),
                    emotion=entry.emotion,
                    intensity=entry.intensity,
                    notes=entry.notes,
                    tags=entry.tags,
                    created_at=entry.created_at.isoformat(),
                    updated_at=entry.updated_at.isoformat()
                )
                for entry in entries[:10]
            ]
            
            return EmotionStatsResponse(
                total_entries=total_entries,
                average_intensity=round(average_intensity, 2),
                emotion_distribution=emotion_distribution,
                recent_entries=recent_entries
            )
    except SQLAlchemyError as error:
        logger.exception("failed to load emotion stats")
        raise HTTPException(status_code=503, detail="Unable to load emotion statistics") from error


@app.delete("/emotions/{date}")
def delete_emotion_entry(
    date: str,
    user: User = Depends(get_authenticated_user),
) -> dict[str, str]:
    """Delete an emotion entry for a specific date."""
    try:
        entry_date = datetime.fromisoformat(date.replace('Z', '+00:00'))
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Invalid date format. Use ISO format (YYYY-MM-DD)") from error
    
    try:
        with Session(get_engine()) as database:
            entry = database.scalar(
                select(EmotionEntry).where(
                    EmotionEntry.user_id == user.id,
                    EmotionEntry.date == entry_date
                )
            )
            
            if entry is None:
                raise HTTPException(status_code=404, detail="Emotion entry not found")
            
            database.delete(entry)
            database.commit()
            
            return {"message": "Emotion entry deleted successfully"}
    except SQLAlchemyError as error:
        logger.exception("failed to delete emotion entry")
        raise HTTPException(status_code=503, detail="Unable to delete emotion entry") from error


@app.get("/conversation/latest-report")
def latest_conversation_report(user: User = Depends(get_authenticated_user)) -> dict[str, Any]:
    try:
        with Session(get_engine()) as database:
            saved_report = database.scalar(
                select(Report)
                .join(WellbeingSession, Report.session_id == WellbeingSession.id)
                .where(
                    Report.user_id == user.id,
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


@app.post("/assessment")
def submit_assessment(
    request: AssessmentRequest,
    user: User = Depends(get_authenticated_user),
    _capacity: None = Depends(admit_ai_work),
) -> dict[str, Any]:

    logger.info("assessment request received")

    if conversation_agent is None:
        logger.warning("assessment rejected because text model is still loading")
        raise HTTPException(status_code=503, detail="Text model is still loading")

    answers = request.answers.model_dump()
    logger.info("assessment payload keys=%s", list(answers.keys()))
    if not any(value.strip() for value in answers.values()):
        logger.warning("assessment rejected because all fields were empty")
        raise HTTPException(status_code=422, detail="At least one assessment answer is required")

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
    logger.info("assessment session saved: session_id=%s", session["id"])
    daily_snapshot = {
        "source": "backend",
        "session": session,
        "report": backend_report,
        "safety": session["safetyStatus"],
    }
    _persist_mode_result(
        user_id=user.id,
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


def _convert_assessment_audio(
    source: Path,
    destination: Path,
    max_duration_seconds: int = 300,
) -> None:
    if shutil.which("ffmpeg") is None:
        raise HTTPException(status_code=503, detail="ffmpeg is required to process recorded audio")

    try:
        result = subprocess.run(
            [
                "ffmpeg", "-nostdin", "-y", "-i", str(source), "-vn", "-t", str(max_duration_seconds),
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
    user: User = Depends(get_authenticated_user),
    _capacity: None = Depends(admit_ai_work),
) -> dict[str, Any]:
    if model_manager is None:
        raise HTTPException(status_code=503, detail="Multimodal model manager is still loading")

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
        logger.info(
            "received video assessment media video_type=%s video_bytes=%d audio_type=%s audio_bytes=%d",
            video.content_type,
            video_path.stat().st_size,
            audio.content_type,
            audio_source_path.stat().st_size,
        )
        multimodal_service = model_manager.multimodal_service()
        if getattr(multimodal_service, "provider", None) == "nvidia_nim":
            analysis_video_path = video_path
        else:
            _convert_assessment_video(video_path, normalized_video_path)
            analysis_video_path = normalized_video_path
        _convert_assessment_audio(audio_source_path, audio_path)

        workflow_result = run_assessment_pipeline(
            str(analysis_video_path),
            str(audio_path),
            str(prompt_path),
            multimodal_service=multimodal_service,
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
            user_id=user.id,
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

    return response


@app.post("/assessment/voice")
def submit_voice_assessment(
    audio: UploadFile = File(...),
    user: User = Depends(get_authenticated_user),
    _capacity: None = Depends(admit_ai_work),
) -> dict[str, Any]:
    if model_manager is None:
        raise HTTPException(status_code=503, detail="Multimodal model manager is still loading")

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
            user_id=user.id,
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

    return response


@app.get("/sessions/latest")
def latest_session(user: User = Depends(get_authenticated_user)) -> dict[str, Any]:
    try:
        with Session(get_engine()) as database:
            saved_session = database.scalar(
                select(WellbeingSession)
                .where(
                    WellbeingSession.user_id == user.id,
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
    return {"source": "backend", "session": None}


@app.post("/conversation/start")
def start_conversation(
    request: ConversationStartRequest,
    user: User = Depends(get_authenticated_user),
) -> dict[str, Any]:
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
    with conversation_start_lock:
        prompt_path = Path(__file__).resolve().parents[1] / "prompts" / prompt_filename
        session_conversation_agent = ConversationAgent(
            text_service=conversation_agent.text_service,
            prompt_file=str(prompt_path),
            resource_retriever=polyu_resource_retriever,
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
            "user_id": user.id,
        }
        session_id = str(uuid4())
        logger.info(
            "created %s conversation session %s with prompt %s",
            request.mode,
            session_id,
            prompt_filename,
        )

        result = _run(session, {"type": "start"})
        _persist_conversation_start(session_id, user.id)
        with sessions_lock:
            sessions[session_id] = session
        logger.info("conversation start result keys=%s", sorted(result.keys()))
        return {"session_id": session_id, **_public_result(result)}


@app.post("/conversation/message")
def conversation_message(
    request: ConversationMessageRequest,
    user: User = Depends(get_authenticated_user),
    _capacity: None = Depends(admit_ai_work),
) -> dict[str, Any]:
    with _locked_session(request.session_id, user.id) as session:
        return _conversation_message(request, session)


def _conversation_message(
    request: ConversationMessageRequest,
    session: dict[str, Any],
) -> dict[str, Any]:
    logger.info("conversation message received for session=%s", request.session_id)
    try:
        result = _run(session, {
            "type": "converse",
            "text": request.text,
            "mode": session.get("mode", "Shallow"),
        })
    except ConversationSafetyUnavailable as error:
        logger.warning("conversation safety check unavailable for session=%s", request.session_id)
        raise HTTPException(
            status_code=503,
            detail="Conversation safety check unavailable. Please try again.",
        ) from error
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
    _persist_conversation_turn(
        request.session_id,
        session,
        WITHHELD_MESSAGE if result.get("blocked") is True else request.text,
        public_result.get("reply"),
    )
    logger.info("conversation message processed for session=%s", request.session_id)
    return {"session_id": request.session_id, **public_result}


@app.post("/conversation/finish")
def finish_conversation(
    request: ConversationFinishRequest,
    user: User = Depends(get_authenticated_user),
    _capacity: None = Depends(admit_ai_work),
) -> dict[str, Any]:
    with _locked_session(request.session_id, user.id) as session:
        return _finish_conversation(request, session)


def _finish_conversation(
    request: ConversationFinishRequest,
    session: dict[str, Any],
) -> dict[str, Any]:
    logger.info("conversation finish requested for session=%s", request.session_id)
    result = _run(session, {"type": "perceive"})
    if result.get("error"):
        logger.warning("conversation finish failed for session=%s: %s", request.session_id, result["error"])
        raise HTTPException(status_code=400, detail=result["error"])
    public_result = _public_result(result)
    _persist_conversation_report(request.session_id, session, public_result)
    with sessions_lock:
        sessions.pop(request.session_id, None)
    logger.info("conversation session closed and saved: %s", request.session_id)
    return {"session_id": request.session_id, **public_result}
