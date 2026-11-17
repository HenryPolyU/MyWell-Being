import importlib
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

import app.account as account_module
import app.auth as auth_module
import app.main as main_module
import app.manage_user as management
from app.auth import AUTH_COOKIE_NAME, PASSWORD_HASHER, get_authenticated_user, get_password_change_user
from app.models import AuthSession, Base, User, WellbeingSession


EMAIL = "trial@example.test"
NEW_PASSWORD = "My own new private password"


@pytest.fixture
def trial_setup(monkeypatch, isolated_authenticated_database):
    engine, existing = isolated_authenticated_database
    postgres_url = os.environ.get("TEMP_PASSWORD_TEST_POSTGRES_URL")
    postgres_engine = None
    schema = f"password_test_{uuid4().hex}"
    if postgres_url:
        postgres_engine = create_engine(postgres_url)
        if postgres_engine.dialect.name != "postgresql":
            raise ValueError("TEMP_PASSWORD_TEST_POSTGRES_URL must point to a PostgreSQL test database.")
        with postgres_engine.begin() as connection:
            connection.execute(CreateSchema(schema))
        engine = postgres_engine.execution_options(schema_translate_map={None: schema})
        Base.metadata.create_all(engine)
        with Session(engine) as database:
            database.add(User(id=existing.id, email=existing.email, password_hash=existing.password_hash))
            database.commit()
    for module in (auth_module, account_module, main_module, management):
        monkeypatch.setattr(module, "get_engine", lambda: engine)
    main_module.app.dependency_overrides.pop(get_authenticated_user, None)
    main_module.app.dependency_overrides.pop(get_password_change_user, None)
    client = TestClient(main_module.app)
    try:
        yield engine, client
    finally:
        client.close()
        if postgres_engine is not None:
            with postgres_engine.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
            postgres_engine.dispose()


def login(client, password, email=EMAIL):
    return client.post("/auth/login", json={"email": email, "password": password})


def change(client, current, new=NEW_PASSWORD):
    return client.post("/account/password", json={"current_password": current, "new_password": new})


def test_create_login_force_change_and_relogin(trial_setup):
    engine, client = trial_setup
    password, expiry = management.issue_temporary_password(" TRIAL@example.test ")
    assert 20 <= len(password) <= 128
    assert datetime.now(timezone.utc) + timedelta(hours=47) < expiry
    with Session(engine) as database:
        user = database.scalar(select(User).where(User.email == EMAIL))
        assert user.must_change_password
        assert user.password_hash != password
        assert PASSWORD_HASHER.verify(password, user.password_hash)
    response = login(client, password)
    assert response.status_code == 200
    assert response.json()["must_change_password"] is True
    assert response.headers["cache-control"] == "no-store"
    assert client.get("/auth/me").json()["must_change_password"] is True
    assert client.get("/account").status_code == 403
    with Session(engine) as database:
        session = database.scalar(select(AuthSession))
        session_expiry = session.expires_at
        if session_expiry.tzinfo is None:
            session_expiry = session_expiry.replace(tzinfo=timezone.utc)
        assert session_expiry <= expiry
    response = change(client, password)
    assert response.status_code == 204
    assert "max-age=0" in response.headers["set-cookie"].lower()
    assert client.get("/auth/me").status_code == 401
    assert login(client, password).status_code == 401
    assert login(client, NEW_PASSWORD).json()["must_change_password"] is False
    assert client.get("/account").status_code == 200
    with Session(engine) as database:
        saved = database.scalar(select(User).where(User.email == EMAIL))
        assert saved.must_change_password is False
        assert saved.temporary_password_expires_at is None


@pytest.mark.parametrize("method,path,payload", [
    ("GET", "/account", None),
    ("GET", "/account/export", None),
    ("POST", "/account/logout-all", None),
    ("POST", "/conversation/start", {"mode": "Shallow"}),
    ("POST", "/conversation/message", {"session_id": "test", "text": "test"}),
    ("POST", "/conversation/finish", {"session_id": "test"}),
    ("GET", "/conversation/latest-report", None),
    ("GET", "/sessions/latest", None),
    ("POST", "/assessment", {"answers": {"situation": "test"}}),
    ("POST", "/survey/routing", {"test_inputs": []}),
    ("GET", "/emotions", None),
    ("GET", "/emotions/stats", None),
    ("POST", "/emotions", {"date": "2026-11-16", "emotion": "calm"}),
    ("DELETE", "/emotions/2026-11-16", None),
    ("POST", "/assessment/voice", None),
    ("POST", "/assessment/video", None),
])
def test_restricted_session_cannot_access_private_apis(trial_setup, method, path, payload):
    _engine, client = trial_setup
    password, _expiry = management.issue_temporary_password(EMAIL)
    assert login(client, password).status_code == 200
    options = {"json": payload}
    if path.startswith("/assessment/") and method == "POST":
        options = {"files": {"audio": ("audio.wav", b"test", "audio/wav")}}
        if path.endswith("video"):
            options["files"]["video"] = ("video.mp4", b"test", "video/mp4")
    response = client.request(method, path, **options)
    assert response.status_code == 403
    assert "temporary password" in response.json()["detail"]
    assert client.post("/auth/logout").status_code == 204


@pytest.mark.parametrize("expiry", [None, datetime(2000, 1, 1, tzinfo=timezone.utc)])
def test_expired_or_missing_expiry_rejects_login_and_existing_session(trial_setup, expiry):
    engine, client = trial_setup
    password, _expires = management.issue_temporary_password(EMAIL)
    assert login(client, password).status_code == 200
    with Session(engine) as database:
        database.execute(update(User).where(User.email == EMAIL).values(temporary_password_expires_at=expiry))
        database.commit()
    assert client.get("/auth/me").status_code == 401
    assert change(client, password).status_code == 401
    response = login(client, password)
    assert response.status_code == 401
    assert response.json()["detail"] == "Email or password is incorrect"


def test_reset_preserves_data_revokes_sessions_and_requires_change(trial_setup):
    engine, client = trial_setup
    assert login(client, "correct horse battery staple", email="test@example.com").status_code == 200
    with Session(engine) as database:
        user = database.scalar(select(User).where(User.email == "test@example.com"))
        user_id = user.id
        database.add(WellbeingSession(user_id=user_id, session_type="test", input_data={"marker": "preserve"}))
        database.commit()
    password, _expiry = management.issue_temporary_password("test@example.com", reset=True)
    assert client.get("/auth/me").status_code == 401
    assert login(client, "correct horse battery staple", email="test@example.com").status_code == 401
    assert login(client, password, email="test@example.com").json()["must_change_password"] is True
    assert client.get("/account/export").status_code == 403
    with Session(engine) as database:
        assert database.scalar(select(WellbeingSession).where(WellbeingSession.user_id == user_id)).input_data == {"marker": "preserve"}


def test_second_issue_invalidates_first_and_all_restricted_sessions(trial_setup):
    _engine, client = trial_setup
    first, _expiry = management.issue_temporary_password(EMAIL)
    assert login(client, first).status_code == 200
    cookie = client.cookies.get(AUTH_COOKIE_NAME)
    second, _expiry = management.issue_temporary_password(EMAIL, reset=True)
    assert second != first
    assert client.get("/auth/me").status_code == 401
    assert login(client, first).status_code == 401
    assert login(client, second).status_code == 200
    assert change(client, second).status_code == 204
    stale = TestClient(main_module.app)
    stale.cookies.set(AUTH_COOKIE_NAME, cookie)
    assert stale.get("/auth/me").status_code == 401
    assert login(client, second).status_code == 401


@pytest.mark.parametrize("kind", ["existing", "missing", "disabled", "invalid_email"])
def test_admin_command_guards(trial_setup, kind):
    engine, _client = trial_setup
    with pytest.raises(ValueError):
        if kind == "existing":
            management.issue_temporary_password("TEST@example.com")
        elif kind == "missing":
            management.issue_temporary_password(EMAIL, reset=True)
        elif kind == "disabled":
            with Session(engine) as database:
                database.execute(update(User).values(is_active=False))
                database.commit()
            management.issue_temporary_password("test@example.com", reset=True)
        else:
            management.issue_temporary_password("invalid\nBcc: other@example.com")


@pytest.mark.parametrize("current,new", [("wrong", NEW_PASSWORD), ("same", "same"), ("correct", "short"), ("correct", " " * 12)])
def test_bad_password_change_keeps_restriction(trial_setup, current, new):
    _engine, client = trial_setup
    password, _expiry = management.issue_temporary_password(EMAIL)
    login(client, password)
    value = password if current in {"correct", "same"} else current
    assert change(client, value, password if current == "same" else new).status_code in {400, 422}
    assert client.get("/account").status_code == 403
    assert client.get("/auth/me").json()["must_change_password"] is True


def test_password_change_checks_origin(trial_setup):
    _engine, client = trial_setup
    password, _expiry = management.issue_temporary_password(EMAIL)
    login(client, password)
    response = client.post(
        "/account/password", headers={"Origin": "https://untrusted.example"},
        json={"current_password": password, "new_password": NEW_PASSWORD},
    )
    assert response.status_code == 403
    assert client.get("/auth/me").json()["must_change_password"] is True


def test_login_cannot_create_session_after_credential_reset(trial_setup):
    _engine, _client = trial_setup
    password, _expiry = management.issue_temporary_password(EMAIL)
    authenticated = auth_module.authenticate_user(EMAIL, password)
    management.issue_temporary_password(EMAIL, reset=True)
    with pytest.raises(HTTPException) as error:
        auth_module.create_auth_session(
            authenticated.id, Response(), expected_password_hash=authenticated.password_hash
        )
    assert error.value.status_code == 401


def test_two_password_changes_cannot_both_succeed(trial_setup, tmp_path, monkeypatch):
    engine, _client = trial_setup
    owns_engine = engine.dialect.name == "sqlite"
    if owns_engine:
        engine = create_engine(f"sqlite:///{tmp_path / 'race.sqlite'}", connect_args={"timeout": 10})
        Base.metadata.create_all(engine)
        for module in (auth_module, account_module, main_module, management):
            monkeypatch.setattr(module, "get_engine", lambda: engine)
    password, _expiry = management.issue_temporary_password(EMAIL)
    clients = [TestClient(main_module.app), TestClient(main_module.app)]
    for client in clients:
        assert login(client, password).status_code == 200
    start = Barrier(2)

    def replace(index):
        start.wait(timeout=5)
        return change(clients[index], password, NEW_PASSWORD + str(index)).status_code

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(replace, range(2)))
        assert results.count(204) == 1
        assert all(result in {204, 400, 401, 409} for result in results)
    finally:
        for client in clients:
            client.close()
        if owns_engine:
            engine.dispose()


def test_cli_displays_credentials_only_on_success(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["manage_user", "create", EMAIL])
    expiry = datetime.now(timezone.utc)
    monkeypatch.setattr(management, "issue_temporary_password", MagicMock(return_value=("test-output-only", expiry)))
    management.main()
    assert "Temporary password: test-output-only" in capsys.readouterr().out
    monkeypatch.setattr(management, "issue_temporary_password", MagicMock(side_effect=SQLAlchemyError("private-test-value")))
    with pytest.raises(SystemExit) as error:
        management.main()
    assert error.value.code == 1
    output = capsys.readouterr()
    assert "private-test-value" not in output.out + output.err
    assert "Temporary password:" not in output.out


def test_migration_preserves_existing_accounts(monkeypatch):
    revision = importlib.import_module("migrations.versions.0006_temporary_passwords")
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT)"))
        connection.execute(text("INSERT INTO users (email) VALUES ('existing@example.test')"))
        monkeypatch.setattr(revision, "op", Operations(MigrationContext.configure(connection)))
        revision.upgrade()
        saved = connection.execute(text("SELECT must_change_password, temporary_password_expires_at FROM users")).one()
        assert saved == (0, None)
        revision.downgrade()
        assert {column["name"] for column in inspect(connection).get_columns("users")} == {"id", "email"}
    engine.dispose()
