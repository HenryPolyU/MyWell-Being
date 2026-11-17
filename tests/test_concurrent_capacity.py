import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event, Lock
from types import SimpleNamespace
from uuid import uuid4

import pytest
import httpx
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

import app.main as main_module
import app.auth as auth_module
import app.persistence as persistence_module
from app.auth import AUTH_COOKIE_NAME, PASSWORD_HASHER, get_authenticated_user, get_password_change_user
from app.capacity import AICapacity
from app.models import Base, User, WellbeingSession
from inference.conversation_agent import ConversationAgent
from inference.conversation_workflow import run_conversation_pipeline
from inference.services import LazyMultimodalService, NvidiaNimTextService


def test_capacity_rejects_full_queue_and_releases_slots():
    capacity = AICapacity(active=1, queued=0, timeout=1)
    with capacity.acquire():
        with pytest.raises(HTTPException) as error:
            with capacity.acquire():
                pass
        assert error.value.status_code == 503
        assert error.value.headers == {"Retry-After": "10"}
    with pytest.raises(ValueError):
        with capacity.acquire():
            raise ValueError("work failed")
    with capacity.acquire():
        pass


def test_capacity_timeout_releases_admission():
    capacity = AICapacity(active=1, queued=1, timeout=0.01)
    with capacity.acquire():
        with pytest.raises(HTTPException) as error:
            with capacity.acquire():
                pass
        assert error.value.status_code == 503
        with pytest.raises(HTTPException) as error:
            with capacity.acquire():
                pass
        assert error.value.status_code == 503
    with capacity.acquire():
        pass


@pytest.mark.parametrize(
    "path,body,files",
    [
        ("/conversation/message", {"session_id": "test", "text": "test"}, None),
        ("/conversation/finish", {"session_id": "test"}, None),
        ("/survey/routing", {"test_inputs": []}, None),
        ("/assessment", {"answers": {"situation": "test"}}, None),
        ("/assessment/voice", None, {"audio": ("voice.wav", b"audio", "audio/wav")}),
        ("/assessment/video", None, {
            "video": ("video.mp4", b"video", "video/mp4"),
            "audio": ("audio.wav", b"audio", "audio/wav"),
        }),
    ],
)
def test_ai_endpoints_report_full_capacity(monkeypatch, path, body, files):
    capacity = AICapacity(active=1, queued=0, timeout=1)
    monkeypatch.setattr("app.capacity.get_ai_capacity", lambda: capacity)
    client = TestClient(main_module.app)
    with capacity.acquire():
        response = client.post(path, json=body, files=files)
        assert client.get("/health").status_code == 200
    assert response.status_code == 503
    assert response.headers["retry-after"] == "10"
    assert "busy" in response.json()["detail"]


@pytest.mark.parametrize("active,queued,timeout", [(0, 1, 1), (1, -1, 1), (1, 1, 0), (1, 1, float("nan"))])
def test_capacity_rejects_invalid_settings(active, queued, timeout):
    with pytest.raises(ValueError):
        AICapacity(active, queued, timeout)


def test_search_citations_are_isolated_between_threads():
    service = NvidiaNimTextService(model_id="test", api_key="test-key")
    barrier = Barrier(2)

    def search(name):
        service.last_search_citations = [{"source_url": f"https://example.org/{name}"}]
        barrier.wait(timeout=5)
        return service.last_search_citations

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(search, ("first", "second")))
    assert results == [
        [{"source_url": "https://example.org/first"}],
        [{"source_url": "https://example.org/second"}],
    ]


def test_concurrent_conversations_return_only_their_own_search_citations(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    service = NvidiaNimTextService(model_id="test", api_key="test-key")
    searches_started = Barrier(2)

    def completion(payload):
        if payload["max_tokens"] == 8:
            return {"message": {"content": "ALLOW"}}
        last_message = payload["messages"][-1]
        if last_message["role"] == "tool":
            return {"message": {"content": "Here is your result."}}
        return {"message": {"tool_calls": [{
            "id": "search",
            "function": {
                "name": "web_search",
                "arguments": json.dumps({"query": last_message["content"]}),
            },
        }]}}

    def search(query, current_events=False):
        citation = {"source_url": f"https://example.org/{query.rsplit(' ', 1)[-1]}"}
        service.last_search_citations.append(citation)
        searches_started.wait(timeout=5)
        return [{"url": citation["source_url"]}]

    monkeypatch.setattr(service, "_request_chat_completion", completion)
    monkeypatch.setattr(service, "_search_web", search)
    agents = [ConversationAgent(text_service=service) for _ in range(2)]

    def converse(index):
        return run_conversation_pipeline(
            agents[index], object(), object(),
            {"type": "converse", "text": f"search online topic {index}"},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(converse, range(2)))
    assert [result["citations"] for result in results] == [
        [{"source_url": "https://example.org/0"}],
        [{"source_url": "https://example.org/1"}],
    ]


def test_same_session_is_serialized_and_rechecked_after_finish(monkeypatch):
    owner = uuid4()
    session = {"user_id": owner}
    monkeypatch.setattr(main_module, "sessions", {"session": session})
    entered = Event()
    release = Event()

    def finish():
        with main_module._locked_session("session", owner):
            entered.set()
            assert release.wait(timeout=5)
            with main_module.sessions_lock:
                main_module.sessions.pop("session")

    def message():
        assert entered.wait(timeout=5)
        with main_module._locked_session("session", owner):
            pytest.fail("A finished session must not accept another message")

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(finish)
        second = pool.submit(message)
        assert entered.wait(timeout=5)
        release.set()
        first.result(timeout=5)
        with pytest.raises(HTTPException) as error:
            second.result(timeout=5)
    assert error.value.status_code == 404


def test_same_session_cannot_run_two_workflows_at_once(monkeypatch):
    owner = uuid4()
    monkeypatch.setattr(main_module, "sessions", {"session": {"user_id": owner}})
    first_entered = Event()
    second_started = Event()
    second_entered = Event()
    release = Event()

    def first():
        with main_module._locked_session("session", owner):
            first_entered.set()
            assert release.wait(timeout=5)

    def second():
        assert first_entered.wait(timeout=5)
        second_started.set()
        with main_module._locked_session("session", owner):
            second_entered.set()

    with ThreadPoolExecutor(max_workers=2) as pool:
        one = pool.submit(first)
        two = pool.submit(second)
        try:
            assert second_started.wait(timeout=5)
            assert not second_entered.wait(timeout=0.1)
        finally:
            release.set()
        one.result(timeout=5)
        two.result(timeout=5)
    assert second_entered.is_set()


def test_multimodal_service_initializes_once_under_concurrency(monkeypatch):
    created = []
    start = Barrier(10)

    def create_service(**_kwargs):
        time.sleep(0.02)
        service = object()
        created.append(service)
        return service

    monkeypatch.setattr("inference.services.NvidiaNimMultimodalService", create_service)
    service = LazyMultimodalService("nvidia_nim", "unused")

    def get_service(_index):
        start.wait(timeout=5)
        return service._get_service()

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(get_service, range(10)))
    assert len(created) == 1
    assert all(result is created[0] for result in results)


def test_ten_users_run_mixed_ai_requests_with_bounded_capacity(monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'concurrency.sqlite'}")
    Base.metadata.create_all(engine)
    password = "test-password-for-concurrency"
    password_hash = PASSWORD_HASHER.hash(password)
    users = [User(email=f"user-{i}@example.test", password_hash=password_hash) for i in range(10)]
    chat_ids = [uuid4(), uuid4()]
    with Session(engine, expire_on_commit=False) as database:
        database.add_all(users)
        database.flush()
        database.add_all([
            WellbeingSession(id=chat_ids[i], user_id=users[i].id, session_type="conversation", conversation=[])
            for i in range(2)
        ])
        database.commit()

    monkeypatch.setattr(main_module, "get_engine", lambda: engine)
    monkeypatch.setattr(auth_module, "get_engine", lambda: engine)
    monkeypatch.setattr(persistence_module, "get_engine", lambda: engine)
    monkeypatch.setenv("MEDIA_STORAGE_DIR", str(tmp_path / "media"))
    main_module.app.dependency_overrides.pop(get_authenticated_user, None)
    main_module.app.dependency_overrides.pop(get_password_change_user, None)
    monkeypatch.setattr(main_module, "sessions", {
        str(chat_ids[i]): {"user_id": users[i].id, "mode": "Shallow"} for i in range(2)
    })
    capacity = AICapacity(active=4, queued=10, timeout=5)
    monkeypatch.setattr("app.capacity.get_ai_capacity", lambda: capacity)
    activity_lock = Lock()
    activity = {"active": 0, "peak": 0}

    def simulate_work():
        with activity_lock:
            activity["active"] += 1
            activity["peak"] = max(activity["peak"], activity["active"])
        time.sleep(0.08)
        with activity_lock:
            activity["active"] -= 1

    def run_conversation(_session, _message):
        simulate_work()
        return {"reply": "Test reply"}

    def run_assessment(*_args, **_kwargs):
        simulate_work()
        return {"report": {"overall_summary": "Test report"}, "scores": {}, "perception_result": {}}

    class Survey:
        def route_from_payload(self, _payload):
            simulate_work()
            return {"routing": {"action": "CONTINUE"}}

    monkeypatch.setattr(main_module, "_run", run_conversation)
    monkeypatch.setattr(main_module, "survey_agent", Survey())
    monkeypatch.setattr(main_module, "conversation_agent", SimpleNamespace(_run_model=lambda *_args: "test"))
    monkeypatch.setattr(main_module, "model_manager", SimpleNamespace(
        multimodal_service=lambda: SimpleNamespace(provider="nvidia_nim")
    ))
    monkeypatch.setattr(main_module, "run_text_assessment_pipeline", run_assessment)
    monkeypatch.setattr(main_module, "run_assessment_pipeline", run_assessment)
    monkeypatch.setattr(main_module, "_convert_assessment_audio", lambda source, target: target.write_bytes(source.read_bytes()))

    login_client = TestClient(main_module.app)
    tokens = []
    for user in users:
        response = login_client.post("/auth/login", json={"email": user.email, "password": password})
        assert response.status_code == 200
        tokens.append(response.cookies[AUTH_COOKIE_NAME])

    async def request(client, index):
        headers = {"cookie": f"{AUTH_COOKIE_NAME}={tokens[index]}"}
        if index < 2:
            return await client.post("/conversation/message", headers=headers, json={
                "session_id": str(chat_ids[index]), "text": f"reflection-{index}",
            })
        if index < 4:
            return await client.post("/survey/routing", headers=headers, json={"test_inputs": []})
        if index < 6:
            return await client.post("/assessment", headers=headers, json={"answers": {"situation": "test"}})
        if index < 8:
            return await client.post("/assessment/voice", headers=headers, files={"audio": ("voice.wav", b"audio", "audio/wav")})
        return await client.post("/assessment/video", headers=headers, files={
            "video": ("video.mp4", b"video", "video/mp4"),
            "audio": ("audio.wav", b"audio", "audio/wav"),
        })

    async def run_requests():
        transport = httpx.ASGITransport(app=main_module.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await asyncio.gather(*(request(client, i) for i in range(10)))

    responses = asyncio.run(run_requests())
    assert [response.status_code for response in responses] == [200] * 10
    assert activity["peak"] == 4
    with Session(engine) as database:
        saved = list(database.scalars(select(WellbeingSession)))
    assert len(saved) == 10
    assert {row.user_id for row in saved} == {user.id for user in users}
    for i, chat_id in enumerate(chat_ids):
        chat = next(row for row in saved if row.id == chat_id)
        assert chat.conversation == [{"user": f"reflection-{i}", "reply": "Test reply"}]
    engine.dispose()
