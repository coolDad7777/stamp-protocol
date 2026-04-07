"""
Pytest configuration for STAMP Protocol tests.

API-level / DB tests use an in-memory SQLite database so they run without
a live PostgreSQL instance.  Pure-logic tests (geofence hash, crypto) do
not request any fixture from this file and are completely unaffected.
"""
import os

import pytest
from sqlalchemy import create_engine, JSON, event
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# ── Ensure dummy env vars exist before any app module is imported ─────────────
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("STAMP_PRIVATE_KEY", "00" * 32)   # 64 hex chars = 32 bytes
os.environ.setdefault("STAMP_PUBLIC_KEY",  "00" * 32)
os.environ.setdefault("SECRET_KEY",        "test-secret-key")
os.environ.setdefault("JWT_PRIVATE_KEY",   "00" * 32)
os.environ.setdefault("JWT_PUBLIC_KEY",    "00" * 32)

from app.db.base import Base  # noqa: E402

# ── Make PostgreSQL-specific types work under SQLite ───────────────────────────
# SQLAlchemy 2.x dispatches via visit_<type> methods on the compiler.
# Patch the SQLite type compiler to handle PG-only types.
from sqlalchemy.dialects.sqlite.base import SQLiteTypeCompiler  # noqa: E402


def _visit_JSONB(self, type_, **kw):
    return self.visit_JSON(type_, **kw)


def _visit_UUID_pg(self, type_, **kw):
    return "VARCHAR(36)"


def _visit_BYTEA(self, type_, **kw):
    return "BLOB"


SQLiteTypeCompiler.visit_JSONB = _visit_JSONB  # type: ignore[attr-defined]
SQLiteTypeCompiler.visit_UUID = _visit_UUID_pg  # type: ignore[attr-defined]
SQLiteTypeCompiler.visit_BYTEA = _visit_BYTEA  # type: ignore[attr-defined]

# ── Shared in-memory SQLite engine ────────────────────────────────────────────
_TEST_ENGINE = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


@event.listens_for(_TEST_ENGINE, "connect")
def _set_pragmas(dbapi_connection, _):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


_TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_TEST_ENGINE)


def _strip_postgres_check_constraints():
    """
    Remove CHECK constraints that use PostgreSQL-only syntax (regex ~, IN list with
    single-quoted strings) that SQLite cannot parse.  Safe to call multiple times.
    """
    from sqlalchemy import CheckConstraint
    for table in Base.metadata.tables.values():
        pg_only = [
            c for c in list(table.constraints)
            if isinstance(c, CheckConstraint) and "~" in str(c.sqltext)
        ]
        for c in pg_only:
            table.constraints.discard(c)


@pytest.fixture(scope="session")
def create_tables():
    """Create all tables once for the full test session (opt-in, not autouse)."""
    # Import models so their metadata is registered on Base
    from app.models import meeting, stamp, user, billing  # noqa: F401
    _strip_postgres_check_constraints()
    Base.metadata.create_all(bind=_TEST_ENGINE)
    yield
    Base.metadata.drop_all(bind=_TEST_ENGINE)


@pytest.fixture
def db_session(create_tables):
    """
    Provide a transactional DB session.  Each test gets a clean slate via
    a savepoint that is rolled back after the test finishes.
    """
    connection = _TEST_ENGINE.connect()
    transaction = connection.begin()
    session = _TestingSessionLocal(bind=connection)

    yield session

    session.close()
    transaction.rollback()
    connection.close()
