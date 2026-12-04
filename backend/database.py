"""Database engine/session setup and configuration.

Reads settings from environment (and a .env file if present). Uses SQLModel on
top of SQLAlchemy with a SQLite database by default.
"""
from __future__ import annotations

import os

from dotenv import load_dotenv
from sqlmodel import Session, SQLModel, create_engine

# Load .env if it exists (no-op when absent). Never commit the real .env.
load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./signal_desk.db")

# check_same_thread=False is required for SQLite under a threaded ASGI server.
_connect_args = (
    {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
)

engine = create_engine(DATABASE_URL, echo=False, connect_args=_connect_args)


def init_db() -> None:
    """Create all tables. Import models so they register with SQLModel."""
    from . import models  # noqa: F401  (ensures tables are registered)

    SQLModel.metadata.create_all(engine)


def get_session() -> Session:
    """FastAPI dependency: yields a session, closing it afterward."""
    with Session(engine) as session:
        yield session
