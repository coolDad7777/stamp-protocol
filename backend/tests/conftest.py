"""
Shared test fixtures and configuration for the STAMP Protocol test suite.

Uses an in-memory SQLite database so tests run without external services.
Environment variables are set before any app module is imported to prevent
pydantic-settings from raising validation errors.
"""

import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

# ---------------------------------------------------------------------------
# Environment must be set BEFORE importing anything from app.*
# ---------------------------------------------------------------------------
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("SECRET_KEY", "test-secret-key-do-not-use-in-production")
os.environ.setdefault("JWT_PRIVATE_KEY", "A9BsfBaK2sdwCrQ8WkudDODTyfMLm7e5Y73p4aQx4A4=")
os.environ.setdefault("JWT_PUBLIC_KEY", "42IIMuS0ulQg-zY6Q0vk1tGi9RqF293VrLB7lrL0bOo=")
os.environ.setdefault("STAMP_PRIVATE_KEY", "D1VkKCjbxn6khtvkgd4gRt8odflPhN5vT-bK-wZUxqA=")
os.environ.setdefault("STAMP_PUBLIC_KEY", "qkihptjgWzHG0K3jWzZ5DW5o8GZWxENUzBaffO7R7zE=")
os.environ.setdefault("LOG_LEVEL", "WARNING")
os.environ.setdefault("ALLOWED_ORIGINS", "[]")

# ---------------------------------------------------------------------------
# App imports (after env is set)
# ---------------------------------------------------------------------------
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.base import Base
from app.db.session import get_db_session_dep
from app.main import app
from app.models.meeting import Meeting, MeetingInstance
from app.models.stamp import Stamp
from app.models.user import User, SponsorRelationship

# ---------------------------------------------------------------------------
# SQLite test engine (in-memory, per test session)
# ---------------------------------------------------------------------------
SQLALCHEMY_TEST_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_TEST_URL,
    connect_args={"check_same_thread": False},
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="session", autouse=True)
def create_tables():
    """Create all tables once for the whole test session."""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Provide a transactional database session that rolls back after each test."""
    connection = engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)

    yield session

    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI test client with the real DB dependency overridden."""

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db_session_dep] = override_get_db

    with TestClient(app, raise_server_exceptions=True) as c:
        yield c

    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Data factories
# ---------------------------------------------------------------------------

def make_user(db: Session, **kwargs) -> User:
    defaults = dict(
        id=uuid.uuid4(),
        username=f"user_{uuid.uuid4().hex[:8]}",
        email=f"user_{uuid.uuid4().hex[:8]}@example.com",
        is_active=True,
        is_verified=True,
    )
    defaults.update(kwargs)
    user = User(**defaults)
    db.add(user)
    db.flush()
    return user


def make_meeting(db: Session, **kwargs) -> Meeting:
    defaults = dict(
        id=uuid.uuid4(),
        name="Test Meeting",
        is_active=True,
        is_public=True,
        latitude=37.7749,
        longitude=-122.4194,
        geohash="9q8yy",
    )
    defaults.update(kwargs)
    meeting = Meeting(**defaults)
    db.add(meeting)
    db.flush()
    return meeting


def make_meeting_instance(db: Session, meeting: Meeting, **kwargs) -> MeetingInstance:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    defaults = dict(
        id=uuid.uuid4(),
        meeting_id=meeting.id,
        start_time=now - timedelta(minutes=30),
        end_time=now + timedelta(minutes=30),
        latitude=meeting.latitude,
        longitude=meeting.longitude,
        geohash=meeting.geohash,
        is_cancelled=False,
        is_virtual=False,
    )
    defaults.update(kwargs)
    instance = MeetingInstance(**defaults)
    db.add(instance)
    db.flush()
    return instance


def make_stamp(db: Session, instance: MeetingInstance, user_id: str, **kwargs) -> Stamp:
    defaults = dict(
        id=uuid.uuid4(),
        token=f"token_{uuid.uuid4().hex}",
        token_hash=f"hash_{uuid.uuid4().hex}",
        meeting_instance_id=instance.id,
        user_id=user_id,
        check_in_time=datetime.utcnow(),
        check_in_geohash="9q8yy",
        is_valid=True,
        signature="",
        public_key_hash="",
    )
    defaults.update(kwargs)
    stamp = Stamp(**defaults)
    db.add(stamp)
    db.flush()
    return stamp
