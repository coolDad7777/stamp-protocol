from sqlalchemy import Column, String, DateTime, Integer, Boolean, Date, Time, JSONB, ForeignKey, UniqueConstraint, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid

from app.db.base import Base


class MeetingLocation(Base):
    __tablename__ = "meeting_locations"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    facility_name = Column(String(255), nullable=False)
    street_address = Column(String(255), nullable=False)
    city = Column(String(100), nullable=False)
    state = Column(String(50), nullable=False)
    zip_code = Column(String(20), nullable=False)
    primary_geohash = Column(String(7), nullable=False, index=True)
    acceptable_geohashes = Column(JSONB, nullable=False, default=[])
    geofence_radius_meters = Column(Integer, default=50)
    verified_by = Column(String(100), nullable=False)
    verification_method = Column(String(50), nullable=False)
    verified_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    
    schedules = relationship("MeetingSchedule", back_populates="location", cascade="all, delete-orphan")
    
    __table_args__ = (
        CheckConstraint("LENGTH(primary_geohash) = 7", name="geohash_length"),
        CheckConstraint("primary_geohash ~ '^[0-9b-hjkmnp-z]+$'", name="geohash_format"),
    )


class MeetingSchedule(Base):
    __tablename__ = "meeting_schedules"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    location_id = Column(UUID(as_uuid=True), ForeignKey("meeting_locations.id"), nullable=False)
    meeting_name = Column(String(255), nullable=False)
    meeting_type = Column(String(50), nullable=False)
    day_of_week = Column(Integer, nullable=False)
    start_time = Column(Time, nullable=False)
    duration_minutes = Column(Integer, nullable=False)
    effective_start_date = Column(Date, nullable=False)
    effective_end_date = Column(Date)
    county_jurisdiction = Column(String(100), nullable=False)
    approved_by = Column(String(100), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    
    location = relationship("MeetingLocation", back_populates="schedules")
    instances = relationship("MeetingInstance", back_populates="schedule", cascade="all, delete-orphan")


class MeetingInstance(Base):
    __tablename__ = "meeting_instances"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    schedule_id = Column(UUID(as_uuid=True), ForeignKey("meeting_schedules.id"), nullable=False)
    meeting_date = Column(Date, nullable=False, index=True)
    start_time = Column(DateTime(timezone=True), nullable=False)
    end_time = Column(DateTime(timezone=True), nullable=False)
    session_token = Column(String(32), unique=True, nullable=False, index=True)
    meeting_salt = Column(String(32), nullable=False)
    is_cancelled = Column(Boolean, default=False, index=True)
    
    schedule = relationship("MeetingSchedule", back_populates="instances")
    stamps = relationship("Stamp", back_populates="instance", cascade="all, delete-orphan")
    
    __table_args__ = (UniqueConstraint('schedule_id', 'meeting_date', name='unique_schedule_date'),)
