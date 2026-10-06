import pytest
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