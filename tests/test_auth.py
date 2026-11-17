import hashlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.main as main_module
from app.auth import AUTH_COOKIE_NAME, get_authenticated_user, get_password_change_user
from app.models import AuthSession


@pytest.fixture
def unauthenticated_client(isolated_authenticated_database):
    _engine, user = isolated_authenticated_database
    main_module.app.dependency_overrides.pop(get_authenticated_user, None)
    main_module.app.dependency_overrides.pop(get_password_change_user, None)
    client = TestClient(main_module.app)
    yield client
    client.close()
    main_module.app.dependency_overrides[get_authenticated_user] = lambda: user


def test_login_creates_hashed_database_session_and_me_returns_user(
    unauthenticated_client, isolated_authenticated_database
):
    engine, user = isolated_authenticated_database

    response = unauthenticated_client.post(
        "/auth/login",
        json={"email": " TEST@example.com ", "password": "correct horse battery staple"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": str(user.id), "email": user.email, "must_change_password": False, "is_admin": False,
    }
    cookie = response.cookies.get(AUTH_COOKIE_NAME)
    assert cookie
    assert AUTH_COOKIE_NAME in response.headers["set-cookie"]
    assert "httponly" in response.headers["set-cookie"].lower()

    with Session(engine) as database:
        auth_session = database.scalar(select(AuthSession))
        assert auth_session is not None
        assert auth_session.user_id == user.id
        assert auth_session.token_hash == hashlib.sha256(cookie.encode()).hexdigest()
        assert auth_session.token_hash != cookie

    me_response = unauthenticated_client.get("/auth/me")
    assert me_response.status_code == 200
    assert me_response.json() == response.json()


def test_login_rejects_invalid_credentials_without_revealing_account(
    unauthenticated_client,
):
    wrong_password = unauthenticated_client.post(
        "/auth/login",
        json={"email": "test@example.com", "password": "wrong password"},
    )
    unknown_user = unauthenticated_client.post(
        "/auth/login",
        json={"email": "nobody@example.com", "password": "wrong password"},
    )

    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()
    assert AUTH_COOKIE_NAME not in wrong_password.cookies


def test_private_api_rejects_requests_without_authentication(unauthenticated_client):
    response = unauthenticated_client.post(
        "/conversation/start",
        json={"mode": "Shallow"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication required"


def test_logout_revokes_session_and_clears_cookie(unauthenticated_client, isolated_authenticated_database):
    engine, _user = isolated_authenticated_database
    login_response = unauthenticated_client.post(
        "/auth/login",
        json={"email": "test@example.com", "password": "correct horse battery staple"},
    )
    assert login_response.status_code == 200

    logout_response = unauthenticated_client.post("/auth/logout")

    assert logout_response.status_code == 204
    assert "max-age=0" in logout_response.headers["set-cookie"].lower()
    assert unauthenticated_client.get("/auth/me").status_code == 401
    with Session(engine) as database:
        auth_session = database.scalar(select(AuthSession))
        assert auth_session is not None
        assert auth_session.revoked_at is not None


def test_browser_requests_reject_unapproved_origin(unauthenticated_client):
    response = unauthenticated_client.post(
        "/auth/login",
        headers={"Origin": "https://attacker.example"},
        json={"email": "test@example.com", "password": "correct horse battery staple"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Request origin is not allowed"
