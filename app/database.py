"""Database connection helpers for the PostgreSQL persistence layer."""

import os
from functools import lru_cache
from typing import Iterator

from sqlalchemy import Engine, URL, create_engine
from sqlalchemy.orm import Session


def get_database_url() -> URL:
    password = os.environ.get("DB_PASSWORD")
    if not password:
        raise RuntimeError("DB_PASSWORD must be set before connecting to the database")

    return URL.create(
        drivername="postgresql+psycopg",
        username=os.environ.get("DB_USER", "mywellbeing"),
        password=password,
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "5432")),
        database=os.environ.get("DB_NAME", "mywellbeing"),
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    return create_engine(get_database_url(), pool_pre_ping=True)


def get_db_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session