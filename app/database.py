"""Database setup.

SQLite is used by default so the project runs with zero external services.
Set ``DATABASE_URL`` to use another SQLAlchemy-supported database, e.g.
``postgresql+psycopg://user:password@localhost:5432/tasks`` (that driver
would need to be installed separately; it is not in requirements.txt).
"""

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./task_management.db")

_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=_connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Declarative base class for all ORM models."""


def get_db():
    """FastAPI dependency that yields a database session and always closes it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create tables if they do not exist yet.

    This is a deliberate simplification for a portfolio project: a production
    service would manage schema changes with migrations (e.g. Alembic)
    instead of ``create_all``.
    """
    # Import models so they are registered on Base.metadata before create_all.
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
