from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

import app.account as account_module
import app.main as main_module
from app.auth import AUTH_COOKIE_NAME, PASSWORD_HASHER, get_authenticated_user, get_password_change_user
from app.models import AuthSession, EmotionEntry, MediaArtifact, Report, User, UserMemoryItem, WellbeingSession


CURRENT_PASSWORD = "correct horse battery staple"
NEW_PASSWORD = "a different long passphrase"


@pytest.fixture(autouse=True)
def account_database(monkeypatch, isolated_authenticated_database):
    engine, user = isolated_authenticated_database
    monkeypatch.setattr(account_module, "get_engine", lambda: engine)
    return engine, user


@pytest.fixture
def clients(account_database):
    _engine, user = account_database
    main_module.app.dependency_overrides.pop(get_authenticated_user, None)
    main_module.app.dependency_overrides.pop(get_password_change_user, None)
    browsers = [TestClient(main_module.app) for _ in range(3)]
    yield browsers
    for browser in browsers:
        browser.close()
    main_module.app.dependency_overrides[get_authenticated_user] = lambda: user


def login(client, email="test@example.com", password=CURRENT_PASSWORD):
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response


def add_other_user(engine):
    with Session(engine) as database:
        user = User(email="other@example.com", password_hash=PASSWORD_HASHER.hash(CURRENT_PASSWORD))
        database.add(user)
        database.commit()
        database.refresh(user)
        return user


def test_account_details_are_private_and_not_cacheable(account_database):
    _engine, user = account_database
    response = TestClient(main_module.app).get("/account")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert set(response.json()) == {"id", "email", "created_at"}
    assert response.json()["id"] == str(user.id)
    assert response.json()["email"] == user.email


@pytest.mark.parametrize(("method", "path", "body"), [
    ("GET", "/account", None),
    ("GET", "/account/export", None),
    ("POST", "/account/password", {"current_password": CURRENT_PASSWORD, "new_password": NEW_PASSWORD}),
    ("POST", "/account/logout-all", None),
])
def test_account_endpoints_require_authentication(clients, method, path, body):
    response = clients[0].request(method, path, json=body)
    assert response.status_code == 401


def test_password_change_revokes_all_own_sessions_but_not_other_accounts(clients, account_database):
    engine, user = account_database
    other = add_other_user(engine)
    login(clients[0])
    login(clients[1])
    login(clients[2], other.email)

    response = clients[0].post("/account/password", json={
        "current_password": CURRENT_PASSWORD, "new_password": NEW_PASSWORD,
    })

    assert response.status_code == 204
    assert response.content == b""
    assert "max-age=0" in response.headers["set-cookie"].lower()
    assert clients[0].get("/account").status_code == 401
    assert clients[1].get("/account").status_code == 401
    assert clients[2].get("/account").status_code == 200
    with Session(engine) as database:
        saved = database.get(User, user.id)
        assert saved is not None
        assert saved.password_hash != NEW_PASSWORD
        assert PASSWORD_HASHER.verify(NEW_PASSWORD, saved.password_hash)
        sessions = database.scalars(select(AuthSession).where(AuthSession.user_id == user.id)).all()
        assert len(sessions) == 2
        assert all(session.revoked_at is not None for session in sessions)
    assert clients[0].post("/auth/login", json={
        "email": user.email, "password": CURRENT_PASSWORD,
    }).status_code == 401
    login(clients[0], password=NEW_PASSWORD)


@pytest.mark.parametrize(("current", "new", "expected_status"), [
    ("wrong password", NEW_PASSWORD, 400),
    ("", NEW_PASSWORD, 400),
    (CURRENT_PASSWORD, "too short", 422),
    (CURRENT_PASSWORD, "a" * 129, 422),
    (CURRENT_PASSWORD, " " * 12, 422),
    (CURRENT_PASSWORD, CURRENT_PASSWORD, 422),
])
def test_invalid_password_changes_preserve_password_and_sessions(
    clients, account_database, current, new, expected_status
):
    engine, user = account_database
    login(clients[0])
    response = clients[0].post("/account/password", json={
        "current_password": current, "new_password": new,
    })
    assert response.status_code == expected_status
    assert "set-cookie" not in response.headers
    assert clients[0].get("/account").status_code == 200
    with Session(engine) as database:
        saved = database.get(User, user.id)
        assert saved is not None
        assert PASSWORD_HASHER.verify(CURRENT_PASSWORD, saved.password_hash)


@pytest.mark.parametrize("length", [12, 128])
def test_password_length_boundaries_are_accepted(account_database, length):
    response = TestClient(main_module.app).post("/account/password", json={
        "current_password": CURRENT_PASSWORD, "new_password": "a" * length,
    })
    assert response.status_code == 204


def test_logout_all_revokes_only_own_sessions(clients, account_database):
    engine, _user = account_database
    other = add_other_user(engine)
    login(clients[0])
    login(clients[1])
    login(clients[2], other.email)

    response = clients[0].post("/account/logout-all")

    assert response.status_code == 204
    assert "max-age=0" in response.headers["set-cookie"].lower()
    assert clients[0].get("/auth/me").status_code == 401
    assert clients[1].get("/auth/me").status_code == 401
    assert clients[2].get("/auth/me").status_code == 200
    login(clients[0])


@pytest.mark.parametrize("path", ["/account/password", "/account/logout-all"])
def test_account_mutations_reject_cross_origin_requests(clients, path):
    login(clients[0])
    response = clients[0].post(
        path,
        headers={"Origin": "https://untrusted.example"},
        json={"current_password": CURRENT_PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert response.status_code == 403
    assert clients[0].get("/account").status_code == 200


def seed_export_rows(database, user, marker):
    session = WellbeingSession(
        user_id=user.id, session_type="conversation",
        conversation=[{"user": marker, "reply": "A reflection"}],
        input_data={"marker": marker}, result_data={"marker": marker},
    )
    database.add(session)
    database.flush()
    database.add_all([
        Report(user_id=user.id, session_id=session.id, content={"summary": marker}),
        EmotionEntry(
            user_id=user.id, date=datetime(2026, 1, 1, tzinfo=timezone.utc),
            emotion="calm", intensity=4, notes=marker, tags=["reflection"],
        ),
        UserMemoryItem(
            user_id=user.id, source_session_id=session.id, content=marker, category="reflection",
        ),
        MediaArtifact(
            user_id=user.id, session_id=session.id, media_role="audio", content_type="audio/wav",
            storage_key=f"private-storage/{marker}.wav", size_bytes=20, sha256="a" * 64,
        ),
    ])


def test_export_contains_only_own_data_and_no_authentication_secrets(account_database):
    engine, user = account_database
    other = add_other_user(engine)
    with Session(engine) as database:
        seed_export_rows(database, user, "own-record")
        seed_export_rows(database, other, "other-record")
        database.commit()

    response = TestClient(main_module.app).get("/account/export")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-disposition"] == 'attachment; filename="mywellbeing-data.json"'
    data = response.json()
    assert data["format_version"] == 1
    assert data["account"]["id"] == str(user.id)
    for name in ("sessions", "reports", "emotions", "memory_items", "media_artifacts"):
        assert len(data[name]) == 1
    for excluded in ("other-record", other.email, "password_hash", "token_hash", "storage_key", "private-storage"):
        assert excluded not in response.text
    assert CURRENT_PASSWORD not in response.text
    assert AUTH_COOKIE_NAME not in response.text


def test_empty_account_export_returns_empty_collections():
    response = TestClient(main_module.app).get("/account/export")
    assert response.status_code == 200
    for name in ("sessions", "reports", "emotions", "memory_items", "media_artifacts"):
        assert response.json()[name] == []


@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/account/export"), ("POST", "/account/logout-all"), ("POST", "/account/password"),
])
def test_database_failures_are_reported_without_success(monkeypatch, method, path):
    def unavailable():
        raise SQLAlchemyError("Database unavailable")

    monkeypatch.setattr(account_module, "get_engine", unavailable)
    response = TestClient(main_module.app).request(method, path, json={
        "current_password": CURRENT_PASSWORD, "new_password": NEW_PASSWORD,
    })
    assert response.status_code == 503
    assert "set-cookie" not in response.headers


def test_password_update_rolls_back_if_session_revocation_fails(monkeypatch, clients, account_database):
    engine, user = account_database
    login(clients[0])

    def fail_revocation(_database, _user_id):
        raise SQLAlchemyError("Revocation failed")

    monkeypatch.setattr(account_module, "_revoke_all_sessions", fail_revocation)
    response = clients[0].post("/account/password", json={
        "current_password": CURRENT_PASSWORD, "new_password": NEW_PASSWORD,
    })
    assert response.status_code == 503
    assert clients[0].get("/auth/me").status_code == 200
    with Session(engine) as database:
        saved = database.get(User, user.id)
        assert saved is not None
        assert PASSWORD_HASHER.verify(CURRENT_PASSWORD, saved.password_hash)
