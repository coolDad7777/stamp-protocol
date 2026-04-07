from sqlalchemy import Column, String, DateTime, Integer, Boolean, Numeric, Text, ForeignKey, CheckConstraint, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid

from app.db.base import Base


class Stamp(Base):
    __tablename__ = "stamps"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    instance_id = Column(UUID(as_uuid=True), ForeignKey("meeting_instances.id"), nullable=False, index=True)
    check_in_geohash = Column(String(7), nullable=False)
    check_in_timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    check_in_latitude = Column(Numeric(10, 7))
    check_in_longitude = Column(Numeric(10, 7))
    check_out_geohash = Column(String(7), nullable=False)
    check_out_timestamp = Column(DateTime(timezone=True), nullable=False)
    check_out_latitude = Column(Numeric(10, 7))
    check_out_longitude = Column(Numeric(10, 7))
    actual_duration_minutes = Column(Integer, nullable=False)
    required_duration_minutes = Column(Integer, nullable=False)
    is_duration_valid = Column(Boolean, nullable=False, index=True)
    check_in_signature = Column(Text, nullable=False)
    check_out_signature = Column(Text, nullable=False)
    user_commitment = Column(String(64), nullable=False, index=True)
    server_challenge_nonce = Column(String(64), nullable=False)
    challenge_response = Column(String(64), nullable=False)
    validation_status = Column(String(20), nullable=False, default="pending", index=True)
    validation_timestamp = Column(DateTime(timezone=True))
    validated_by = Column(String(100))
    qr_rotation_indexes_used = Column(JSONB, default=[])
    
    user = relationship("User", back_populates="stamps")
    instance = relationship("MeetingInstance", back_populates="stamps")
    billing_record = relationship("BillingRecord", back_populates="stamp", uselist=False)
    
    __table_args__ = (
        CheckConstraint("check_in_geohash ~ '^[0-9b-hjkmnp-z]+$'", name="valid_checkin_geohash"),
        CheckConstraint("LENGTH(check_in_geohash) = 7", name="checkin_geohash_length"),
        Index('idx_stamps_user_date', 'user_id', 'check_in_timestamp'),
    )
