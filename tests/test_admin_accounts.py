import importlib
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

import app.account as account_module
import app.admin as admin_module
import app.auth as auth_module
import app.main as main_module
import app.manage_user as management
from app.auth import PASSWORD_HASHER, get_authenticated_user, get_password_change_user
from app.models import AdminAccountOperation, AuthSession, Base, User, WellbeingSession


ADMIN_EMAIL = "administrator@example.test"
ADMIN_PASSWORD = "Admin test password for fixtures"


@pytest.fixture
def admin_setup(monkeypatch, isolated_authenticated_database):
    engine, _existing = isolated_authenticated_database
    postgres_url = os.environ.get("TEMP_PASSWORD_TEST_POSTGRES_URL")
    postgres_engine = None
    schema = f"admin_test_{uuid4().hex}"
    if postgres_url:
        postgres_engine = create_engine(postgres_url)
        if postgres_engine.dialect.name != "postgresql":
            raise ValueError("TEMP_PASSWORD_TEST_POSTGRES_URL must point to a PostgreSQL test database.")
        with postgres_engine.begin() as connection:
            connection.execute(CreateSchema(schema))
        engine = postgres_engine.execution_options(schema_translate_map={None: schema})
        Base.metadata.create_all(engine)
    for module in (auth_module, account_module, admin_module, main_module, management):
        monkeypatch.setattr(module, "get_engine", lambda: engine)
    main_module.app.dependency_overrides.pop(get_authenticated_user, None)
    main_module.app.dependency_overrides.pop(get_password_change_user, None)
    with Session(engine) as database:
        administrator = User(
            email=ADMIN_EMAIL, password_hash=PASSWORD_HASHER.hash(ADMIN_PASSWORD), is_admin=True,
        )
        database.add(administrator)
        database.commit()
        admin_id = administrator.id
    client = TestClient(main_module.app)
    assert client.post("/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}).status_code == 200
    try:
        yield engine, client, admin_id
    finally:
        client.close()
        if postgres_engine is not None:
            with postgres_engine.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
            postgres_engine.dispose()


def upload(client, content, action="preview"):
    return client.post(
        f"/admin/users/{action}",
        files={"file": ("participants.csv", content.encode("utf-8") if isinstance(content, str) else content, "text/csv")},
    )


@pytest.mark.parametrize("identity", ["anonymous", "ordinary", "temporary_admin", "expired_admin", "disabled_admin"])
@pytest.mark.parametrize("action", ["preview", "import", "reset", "operations"])
def test_admin_endpoints_enforce_role_and_first_change(admin_setup, identity, action):
    engine, client, admin_id = admin_setup
    with Session(engine) as database:
        user = database.get(User, admin_id)
        if identity == "ordinary":
            user.is_admin = False
        elif identity == "temporary_admin":
            user.must_change_password = True
            user.temporary_password_expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
        elif identity == "expired_admin":
            user.must_change_password = True
            user.temporary_password_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        elif identity == "disabled_admin":
            user.is_active = False
        database.commit()
    if identity == "anonymous":
        client.cookies.clear()
    response = (
        client.get("/admin/users/operations") if action == "operations" else
        client.post("/admin/users/reset", json={"email": "target@example.test"}) if action == "reset" else
        upload(client, "email\ntarget@example.test", action)
    )
    assert response.status_code == (401 if identity in {"anonymous", "expired_admin", "disabled_admin"} else 403)
    assert "temporary_password" not in response.text


def test_preview_validates_without_writing_or_creating_passwords(admin_setup, monkeypatch):
    engine, client, _admin_id = admin_setup
    generator = MagicMock(side_effect=AssertionError("Preview must not generate credentials"))
    monkeypatch.setattr(admin_module, "temporary_credentials", generator)
    response = upload(client, f"\ufeffemail\r\n Fresh@example.test \r\nFRESH@EXAMPLE.TEST\r\nbad\r\n{ADMIN_EMAIL}\r\nextra@example.test,extra")
    assert response.status_code == 200
    rows = response.json()["rows"]
    assert [row["status"] for row in rows] == ["ready", "duplicate", "invalid", "existing", "invalid"]
    assert rows[0]["email"] == "fresh@example.test"
    assert all(row["temporary_password"] is None for row in rows)
    assert response.headers["cache-control"] == "no-store"
    with Session(engine) as database:
        assert database.scalar(select(func.count()).select_from(AdminAccountOperation)) == 0
        assert database.scalar(select(User).where(User.email == "fresh@example.test")) is None


def test_three_hundred_real_accounts_are_unique_retry_safe_and_can_complete_onboarding(admin_setup, caplog):
    engine, client, admin_id = admin_setup
    csv = "email\n" + "\n".join(f"participant{i:03}@example.test" for i in range(300))
    preview = upload(client, csv)
    assert len(preview.json()["rows"]) == 300
    assert all(row["status"] == "ready" for row in preview.json()["rows"])
    response = upload(client, csv, "import")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    result = response.json()
    rows = result["rows"]
    assert len(rows) == 300
    passwords = {row["temporary_password"] for row in rows}
    assert len(passwords) == 300
    assert all(password[0].isascii() and password[0].isalpha() for password in passwords)
    assert all(row["status"] == "created" and row["expires_at"] for row in rows)
    with Session(engine) as database:
        users = list(database.scalars(select(User).where(User.email.like("participant%"))))
        assert len(users) == 300
        hashes = {user.email: user.password_hash for user in users}
        assert all(not user.is_admin and user.must_change_password for user in users)
        assert all(user.password_hash not in passwords for user in users)
        audit = database.get(AdminAccountOperation, UUID(result["operation_id"]))
        assert audit.actor_id == admin_id
        assert (audit.created_count, audit.skipped_count, audit.invalid_count) == (300, 0, 0)
    for password in passwords:
        assert password not in caplog.text
    retry = upload(client, csv, "import")
    assert retry.status_code == 200
    assert all(row["status"] == "existing" and row["temporary_password"] is None for row in retry.json()["rows"])
    with Session(engine) as database:
        assert {user.email: user.password_hash for user in database.scalars(select(User).where(User.email.like("participant%")))} == hashes
    participant = TestClient(main_module.app)
    try:
        first = rows[0]
        assert participant.post("/auth/login", json={"email": first["email"], "password": first["temporary_password"]}).json()["must_change_password"]
        assert participant.get("/admin/users/operations").status_code == 403
        assert participant.get("/account").status_code == 403
        assert participant.post("/account/password", json={
            "current_password": first["temporary_password"], "new_password": "Participant's chosen password",
        }).status_code == 204
        assert participant.post("/auth/login", json={"email": first["email"], "password": "Participant's chosen password"}).status_code == 200
        assert participant.get("/account").status_code == 200
        assert participant.get("/admin/users/operations").status_code == 403
    finally:
        participant.close()
    history = client.get("/admin/users/operations")
    assert history.status_code == 200
    assert len(history.json()) == 2
    assert set(history.json()[0]) == {
        "id", "actor_id", "action", "created_count", "skipped_count", "invalid_count", "created_at",
    }


@pytest.mark.parametrize("content,status", [
    ("", 422), ("other\nu@example.test", 422), ("email,name\nu@example.test,name", 422),
    ("email\n", 422), (b"\xff\xff", 422), ('email\n"unterminated', 422),
    ("email\n" + "\n".join(f"u{i}@example.test" for i in range(501)), 422),
    (b"x" * (128 * 1024 + 1), 413),
])
def test_csv_limits_and_structure(admin_setup, content, status):
    _engine, client, _admin_id = admin_setup
    assert upload(client, content).status_code == status
    assert upload(client, content, "import").status_code == status


def test_import_mixed_results_and_insert_conflict_never_replace_existing_password(admin_setup, monkeypatch):
    engine, client, _admin_id = admin_setup
    response = upload(client, f"email\nnew@example.test\nNEW@example.test\ninvalid\n{ADMIN_EMAIL}", "import")
    assert [row["status"] for row in response.json()["rows"]] == ["created", "duplicate", "invalid", "existing"]
    monkeypatch.setattr(admin_module, "_mark_existing", lambda database, rows: None)
    conflict = upload(client, f"email\n{ADMIN_EMAIL}", "import")
    assert conflict.status_code == 200
    assert conflict.json()["rows"][0]["status"] == "existing"
    assert conflict.json()["rows"][0]["temporary_password"] is None
    with Session(engine) as database:
        admin = database.scalar(select(User).where(User.email == ADMIN_EMAIL))
        assert PASSWORD_HASHER.verify(ADMIN_PASSWORD, admin.password_hash)
        assert admin.is_admin


def test_failure_rolls_back_all_users_and_does_not_expose_sql_parameters(admin_setup, monkeypatch, caplog):
    engine, client, _admin_id = admin_setup
    real = admin_module.temporary_credentials
    credential = real()
    monkeypatch.setattr(
        admin_module, "temporary_credentials",
        MagicMock(side_effect=[credential, SQLAlchemyError(f"sensitive parameter: {credential[0]}")]),
    )
    response = upload(client, "email\nfirst@example.test\nsecond@example.test", "import")
    assert response.status_code == 503
    assert credential[0] not in response.text + caplog.text
    assert "temporary_password" not in response.text
    with Session(engine) as database:
        assert database.scalar(select(User).where(User.email.in_(["first@example.test", "second@example.test"]))) is None
        assert database.scalar(select(func.count()).select_from(AdminAccountOperation)) == 0
    # The slot is released on failure.
    assert admin_module.provisioning_slot.acquire(blocking=False)
    admin_module.provisioning_slot.release()


def test_only_one_provisioning_operation_runs_at_a_time(admin_setup):
    _engine, client, _admin_id = admin_setup
    assert admin_module.provisioning_slot.acquire(blocking=False)
    try:
        for action in ("import", "reset"):
            response = (
                upload(client, "email\nnew@example.test", action) if action == "import" else
                client.post("/admin/users/reset", json={"email": "new@example.test"})
            )
            assert response.status_code == 429
            assert response.headers["retry-after"] == "30"
    finally:
        admin_module.provisioning_slot.release()


def test_import_and_reset_reject_cross_origin_requests(admin_setup):
    _engine, client, _admin_id = admin_setup
    response = client.post("/admin/users/import", headers={"Origin": "https://untrusted.example"}, files={
        "file": ("users.csv", b"email\nnew@example.test", "text/csv"),
    })
    assert response.status_code == 403
    assert client.post("/admin/users/reset", headers={"Origin": "https://untrusted.example"}, json={
        "email": "new@example.test",
    }).status_code == 403


def test_web_reset_revokes_sessions_and_preserves_participant_data(admin_setup):
    engine, client, _admin_id = admin_setup
    password, _expiry = management.issue_temporary_password("reset@example.test")
    participant = TestClient(main_module.app)
    try:
        assert participant.post("/auth/login", json={"email": "reset@example.test", "password": password}).status_code == 200
        with Session(engine) as database:
            user = database.scalar(select(User).where(User.email == "reset@example.test"))
            user_id = user.id
            database.add(WellbeingSession(user_id=user_id, session_type="test", input_data={"preserve": True}))
            database.commit()
        response = client.post("/admin/users/reset", json={"email": "RESET@example.test"})
        assert response.status_code == 200
        new_password = response.json()["rows"][0]["temporary_password"]
        assert new_password != password
        assert participant.get("/auth/me").status_code == 401
        assert participant.post("/auth/login", json={"email": "reset@example.test", "password": password}).status_code == 401
        assert participant.post("/auth/login", json={"email": "reset@example.test", "password": new_password}).json()["must_change_password"]
        with Session(engine) as database:
            assert database.scalar(select(WellbeingSession).where(WellbeingSession.user_id == user_id)).input_data == {"preserve": True}
            sessions = list(database.scalars(select(AuthSession).where(AuthSession.user_id == user_id)))
            assert any(session.revoked_at for session in sessions)
            assert database.scalar(select(AdminAccountOperation)).action == "reset"
    finally:
        participant.close()


@pytest.mark.parametrize("target,status", [("missing@example.test", 404), (ADMIN_EMAIL, 403), ("bad", 422)])
def test_reset_guardrails(admin_setup, target, status):
    _engine, client, _admin_id = admin_setup
    assert client.post("/admin/users/reset", json={"email": target}).status_code == status


def test_disabled_participant_is_not_reactivated(admin_setup):
    engine, client, _admin_id = admin_setup
    management.issue_temporary_password("disabled@example.test")
    with Session(engine) as database:
        database.execute(update(User).where(User.email == "disabled@example.test").values(is_active=False))
        database.commit()
    assert client.post("/admin/users/reset", json={"email": "disabled@example.test"}).status_code == 403


def test_admin_created_explicitly_cannot_use_backend_before_changing_password(admin_setup):
    _engine, _client, _admin_id = admin_setup
    password, _expiry = management.issue_temporary_password("new-admin@example.test", admin=True)
    client = TestClient(main_module.app)
    try:
        response = client.post("/auth/login", json={"email": "new-admin@example.test", "password": password})
        assert response.json()["is_admin"]
        assert client.get("/admin/users/operations").status_code == 403
        assert client.post("/account/password", json={
            "current_password": password, "new_password": "New admin chosen password",
        }).status_code == 204
        assert client.post("/auth/login", json={"email": "new-admin@example.test", "password": "New admin chosen password"}).status_code == 200
        assert client.get("/admin/users/operations").status_code == 200
    finally:
        client.close()
    with pytest.raises(ValueError):
        management.issue_temporary_password("new-admin@example.test", admin=True)
    with pytest.raises(ValueError):
        management.issue_temporary_password("new-admin@example.test", admin=True, reset=True)


def test_admin_migration_does_not_promote_existing_accounts(monkeypatch):
    revision = importlib.import_module("migrations.versions.0007_admin_accounts")
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (id CHAR(32) PRIMARY KEY, email TEXT)"))
        connection.execute(text("INSERT INTO users (id, email) VALUES ('1234', 'existing@example.test')"))
        monkeypatch.setattr(revision, "op", Operations(MigrationContext.configure(connection)))
        revision.upgrade()
        assert connection.scalar(text("SELECT is_admin FROM users")) == 0
        assert "admin_account_operations" in inspect(connection).get_table_names()
        revision.downgrade()
        assert {column["name"] for column in inspect(connection).get_columns("users")} == {"id", "email"}
        assert "admin_account_operations" not in inspect(connection).get_table_names()
    engine.dispose()
