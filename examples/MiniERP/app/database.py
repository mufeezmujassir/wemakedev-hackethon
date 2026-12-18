"""Repository-root-relative SQLite configuration for MiniERP."""
from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_URL = f"sqlite:///{(ROOT / 'data' / 'minierp.sqlite').as_posix()}"


def database_url() -> str:
    return os.getenv("MINIERP_DATABASE_URL", DEFAULT_URL)


def create_engine_for_url(url: str | None = None) -> Engine:
    selected = url or database_url()
    kwargs = {"future": True}
    if selected.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
    engine = create_engine(selected, **kwargs)
    if selected.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def sqlite_pragmas(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()
    return engine


_engine = None
SessionLocal = sessionmaker(autoflush=False, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    global _engine
    if _engine is None:
        _engine = create_engine_for_url()
        SessionLocal.configure(bind=_engine)
    with SessionLocal() as session:
        yield session
