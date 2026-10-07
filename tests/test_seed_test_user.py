import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import app.set_test_user_password as password_module
from app.models import Base, User
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

import app.seed_test_user as seed_module
from app.models import Base, User


def test_seed_test_user_is_idempotent_and_hashes_an_unusable_password(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(seed_module, "get_engine", lambda: engine)
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEV_TEST_USER_EMAIL", "  TDG@POLYU.EDU.HK  ")

    first_user = seed_module.seed_development_test_user()
    second_user = seed_module.seed_development_test_user()

    assert first_user.id == second_user.id
    assert first_user.email == "tdg@polyu.edu.hk"
    assert first_user.password_hash.startswith("$argon2id$")
    with Session(engine) as database:
        assert len(database.scalars(select(User)).all()) == 1


def test_seed_test_user_is_blocked_outside_development(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DEV_TEST_USER_EMAIL", "tdg@polyu.edu.hk")

    with pytest.raises(RuntimeError, match="APP_ENV=development"):
        seed_module.seed_development_test_user()


def test_test_account_accepts_short_nonempty_password(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as database:
        database.add(User(email="tdg@polyu.edu.hk", password_hash="old-hash"))
        database.commit()

    monkeypatch.setattr(password_module, "get_engine", lambda: engine)
    monkeypatch.setattr(password_module.getpass, "getpass", lambda _prompt: "abc")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEV_TEST_USER_EMAIL", "tdg@polyu.edu.hk")

    assert password_module.set_test_user_password() == "tdg@polyu.edu.hk"
    with Session(engine) as database:
        user = database.query(User).one()
        assert user.password_hash != "old-hash"
        assert password_module.PASSWORD_HASHER.verify("abc", user.password_hash)


def test_test_account_rejects_empty_password(monkeypatch):
    monkeypatch.setattr(password_module.getpass, "getpass", lambda _prompt: "")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEV_TEST_USER_EMAIL", "tdg@polyu.edu.hk")

    with pytest.raises(ValueError, match="must not be empty"):
        password_module.set_test_user_password()