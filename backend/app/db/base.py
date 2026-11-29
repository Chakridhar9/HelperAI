"""SQLAlchemy 2.0 Declarative Base and model imports for Alembic."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all HelperAI ORM models."""
