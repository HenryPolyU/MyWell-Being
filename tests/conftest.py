import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import app.auth as auth_module
import app.main as main_module
import app.persistence as persistence_module
from app.auth import PASSWORD_HASHER, get_authenticated_user, get_password_change_user
from app.models import Base, User


@pytest.fixture(autouse=True)
def isolated_authenticated_database(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_user = User(
        email="test@example.com",
        password_hash=PASSWORD_HASHER.hash("correct horse battery staple"),
    )
    with Session(engine) as database:
        database.add(test_user)
        database.commit()
        database.refresh(test_user)

    monkeypatch.setattr(main_module, "get_engine", lambda: engine)
    monkeypatch.setattr(auth_module, "get_engine", lambda: engine)
    monkeypatch.setattr(persistence_module, "get_engine", lambda: engine)
    main_module.app.dependency_overrides[get_authenticated_user] = lambda: test_user
    main_module.app.dependency_overrides[get_password_change_user] = lambda: test_user
    yield engine, test_user
    main_module.app.dependency_overrides.pop(get_authenticated_user, None)
    main_module.app.dependency_overrides.pop(get_password_change_user, None)
    engine.dispose()
