from sqlalchemy import Column, String, DateTime, Integer, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID, BYTEA
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid

from app.db.base import Base


class User(Base):
    __tablename__ = "users"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    anonymous_id = Column(String(64), unique=True, nullable=False, index=True)
    device_public_key = Column(BYTEA, nullable=False)
    device_fingerprint = Column(String(64), nullable=False, index=True)
    jurisdiction_id = Column(String(100), nullable=False, index=True)
    data_retention_days = Column(Integer, default=90)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    last_seen = Column(DateTime(timezone=True))
    
    stamps = relationship("Stamp", back_populates="user", cascade="all, delete-orphan")
    enrollments = relationship("ClientEnrollment", back_populates="user", cascade="all, delete-orphan")
    
    __table_args__ = (
        CheckConstraint("anonymous_id ~ '^[A-Za-z0-9-_]{32,64}$'", name="valid_anonymous_id"),
    )
