"""
Database setup for ReviewLens using SQLAlchemy.

Supports SQLite out of the box and can switch to PostgreSQL simply by changing
`DATABASE_URL` in `.env`.
"""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import BACKEND_DIR, get_settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def build_engine(database_url: str | None = None):
    """Create a SQLAlchemy engine with SQLite-specific flags when needed."""
    url = database_url or get_settings().database_url
    if url == "sqlite:///./reviewlens.db":
        url = f"sqlite:///{(BACKEND_DIR / 'reviewlens.db').as_posix()}"
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args, future=True)


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)


def init_db() -> None:
    """Create all database tables if they do not exist yet."""
    # Import models here so SQLAlchemy registers every table before create_all().
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a database session and closes it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
