from datetime import datetime, time
from sqlalchemy import Column, String, Boolean, DateTime, Time, Integer, Float, Text, Uuid

import uuid
from ..db.base import Base


class Meeting(Base):
    __tablename__ = "meetings"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    description = Column(Text)
    meeting_type = Column(String(50))  # AA, NA, etc.
    language = Column(String(50), default="en")

    # Location
    address = Column(Text)
    latitude = Column(Float)
    longitude = Column(Float)
    geohash = Column(String(12), index=True)  # Geohash for location queries
    location_accuracy = Column(Integer, default=7)  # Geohash precision

    # Contact (optional, for verification)
    contact_phone_hash = Column(String(64))  # Hashed phone number
    contact_email = Column(String(255))

    # Privacy settings
    is_public = Column(Boolean, default=True)
    requires_verification = Column(Boolean, default=False)

    # Status
    is_active = Column(Boolean, default=True)
    verified_at = Column(DateTime)
    verified_by = Column(Uuid(as_uuid=True))  # User who verified

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<Meeting(id={self.id}, name={self.name})>"


class MeetingSchedule(Base):
    __tablename__ = "meeting_schedules"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meeting_id = Column(Uuid(as_uuid=True), index=True, nullable=False)

    # Schedule
    day_of_week = Column(Integer)  # 0=Monday, 6=Sunday
    start_time = Column(Time, nullable=False)
    duration_minutes = Column(Integer, default=60)

    # Recurrence
    is_recurring = Column(Boolean, default=True)
    recurrence_pattern = Column(String(50))  # weekly, biweekly, monthly

    # Timezone
    timezone = Column(String(50), default="UTC")

    # Virtual meeting support
    is_virtual = Column(Boolean, default=False)
    virtual_link = Column(Text)
    virtual_password = Column(String(100))

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<MeetingSchedule(id={self.id}, meeting_id={self.meeting_id})>"


class MeetingInstance(Base):
    __tablename__ = "meeting_instances"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meeting_id = Column(Uuid(as_uuid=True), index=True, nullable=False)
    schedule_id = Column(Uuid(as_uuid=True), index=True)

    # Instance specific details
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)

    # Location (can override meeting location)
    latitude = Column(Float)
    longitude = Column(Float)
    geohash = Column(String(12), index=True)

    # Virtual meeting
    is_virtual = Column(Boolean, default=False)
    virtual_link = Column(Text)

    # Attendance tracking
    expected_attendance = Column(Integer)
    actual_attendance = Column(Integer)

    # Status
    is_cancelled = Column(Boolean, default=False)
    cancellation_reason = Column(Text)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<MeetingInstance(id={self.id}, meeting_id={self.meeting_id}, start={self.start_time})>"
