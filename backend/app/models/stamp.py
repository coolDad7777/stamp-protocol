from datetime import datetime
from sqlalchemy import Column, String, Boolean, DateTime, Text, Integer, Uuid

import uuid
from ..db.base import Base


class Stamp(Base):
    __tablename__ = "stamps"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    token = Column(
        Text, unique=True, index=True, nullable=False
    )  # Encrypted stamp token
    token_hash = Column(String(64), unique=True, index=True)  # SHA256 hash of token

    # References
    meeting_instance_id = Column(Uuid(as_uuid=True), index=True, nullable=False)
    user_id = Column(Uuid(as_uuid=True), index=True, nullable=False)

    # Check-in/check-out times
    check_in_time = Column(DateTime, nullable=False)
    check_out_time = Column(DateTime)

    # Location verification
    check_in_geohash = Column(String(12), index=True)
    check_out_geohash = Column(String(12), index=True)

    # Device info (hashed)
    device_id = Column(String(64))
    device_type = Column(String(50))

    # Cryptographic verification
    signature = Column(Text)  # Ed25519 signature
    public_key_hash = Column(String(64))  # Hash of public key used

    # Validity
    is_valid = Column(Boolean, default=True)
    invalidated_at = Column(DateTime)
    invalidation_reason = Column(Text)

    # Sponsor verification
    verified_by_sponsor = Column(Uuid(as_uuid=True), index=True)
    verified_at = Column(DateTime)
    verification_note = Column(Text)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<Stamp(id={self.id}, meeting_instance={self.meeting_instance_id})>"


class StampVerification(Base):
    __tablename__ = "stamp_verifications"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    stamp_id = Column(Uuid(as_uuid=True), index=True, nullable=False)
    sponsor_id = Column(Uuid(as_uuid=True), index=True, nullable=False)

    # Verification details
    verification_method = Column(String(50))  # qrcode, manual, automated
    verification_code = Column(String(64))  # One-time code used
    geohash_match = Column(Boolean)
    time_match = Column(Boolean)
    duration_match = Column(Boolean)

    # Result
    is_verified = Column(Boolean, default=False)
    verification_score = Column(Integer)  # 0-100 confidence score
    verification_notes = Column(Text)

    # Privacy
    sponsee_consent = Column(Boolean, default=True)
    consent_recorded_at = Column(DateTime)

    created_at = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<StampVerification(id={self.id}, stamp={self.stamp_id}, sponsor={self.sponsor_id})>"


class StampAuditLog(Base):
    __tablename__ = "stamp_audit_log"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    stamp_id = Column(Uuid(as_uuid=True), index=True)
    action = Column(String(50), nullable=False)  # create, verify, invalidate, etc.
    actor_id = Column(Uuid(as_uuid=True), index=True)
    actor_type = Column(String(50))  # user, sponsor, system

    # Changes
    old_values = Column(Text)  # JSON of old values
    new_values = Column(Text)  # JSON of new values

    # Context
    ip_address = Column(String(45))  # IPv4 or IPv6
    user_agent = Column(Text)
    geohash = Column(String(12))

    created_at = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<StampAuditLog(id={self.id}, stamp={self.stamp_id}, action={self.action})>"
