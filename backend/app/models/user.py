from datetime import datetime
from sqlalchemy import Column, String, Boolean, DateTime, Text, Uuid
import uuid
from ..db.base import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username = Column(String(100), unique=True, index=True, nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    phone_hash = Column(String(64), unique=True, index=True)  # Hashed phone number
    full_name = Column(String(255))
    is_sponsor = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Password (hashed with bcrypt)
    password_hash = Column(String(255), nullable=True)

    # For privacy, we don't store recovery info directly
    recovery_anonymous_id = Column(String(64), unique=True, index=True)

    def __repr__(self):
        return f"<User(id={self.id}, username={self.username})>"


class UserSession(Base):
    __tablename__ = "user_sessions"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(Uuid(as_uuid=True), index=True, nullable=False)
    device_id = Column(String(64))  # Hashed device identifier
    access_token = Column(Text)
    refresh_token = Column(Text)
    last_active = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<UserSession(id={self.id}, user_id={self.user_id})>"


class SponsorRelationship(Base):
    __tablename__ = "sponsor_relationships"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sponsor_id = Column(Uuid(as_uuid=True), index=True, nullable=False)
    sponsee_id = Column(Uuid(as_uuid=True), index=True, nullable=False)
    verification_code = Column(String(64))  # One-time code for verification setup
    is_active = Column(Boolean, default=True)
    verified_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<SponsorRelationship(id={self.id}, sponsor={self.sponsor_id}, sponsee={self.sponsee_id})>"
