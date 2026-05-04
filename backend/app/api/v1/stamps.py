from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field, validator
from typing import Optional, List
from datetime import datetime, timezone
import re
import uuid
import hashlib
import secrets

from app.db.session import get_db
from app.models.user import User
from app.models.meeting import MeetingInstance
from app.models.stamp import Stamp
from app.core.crypto import CryptoManager, GeohashCrypto, StampTokenGenerator, QRCodeGenerator
from app.core.security import get_current_user
from app.core.config import settings


router = APIRouter()
security = HTTPBearer()
crypto = CryptoManager()


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize client or DB datetimes so duration math never mixes naive and aware."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class CheckInRequest(BaseModel):
    instance_id: str
    geohash: str = Field(..., min_length=7, max_length=7)
    timestamp: datetime
    device_location_hash: str
    """Client-side binding of device + location context (e.g. HMAC or app attestation digest)."""
    commitment_hash: str = Field(
        ...,
        min_length=64,
        max_length=64,
        description="SHA-256 (hex) of a client-held secret; same secret must be sent as `commitment` at check-out.",
    )
    nonce: str = Field(..., min_length=32)
    signature: str

    @validator('geohash')
    def geohash_format(cls, v: str) -> str:
        if not GeohashCrypto.is_valid(v):
            raise ValueError('geohash contains invalid characters or wrong length')
        return v

    @validator('commitment_hash')
    def commitment_hash_hex(cls, v: str) -> str:
        lowered = v.lower()
        if not re.fullmatch(r'[0-9a-f]{64}', lowered):
            raise ValueError('commitment_hash must be 64 lowercase hex characters (SHA-256)')
        return lowered


class CheckInResponse(BaseModel):
    stamp_id: str
    check_in_verified: bool
    check_out_deadline: datetime
    required_geohashes: List[str]
    server_challenge: str


class CheckOutRequest(BaseModel):
    stamp_id: str
    geohash: str = Field(..., min_length=7, max_length=7)
    timestamp: datetime
    commitment: str
    challenge_response: str
    signature: str

    @validator('geohash')
    def geohash_format(cls, v: str) -> str:
        if not GeohashCrypto.is_valid(v):
            raise ValueError('geohash contains invalid characters or wrong length')
        return v


class CheckOutResponse(BaseModel):
    stamp_id: str
    status: str
    duration_minutes: int
    qr_payload: str


class StampVerificationRequest(BaseModel):
    qr_payload: str


class StampVerificationResponse(BaseModel):
    valid: bool
    stamp_id: Optional[str] = None
    error: Optional[str] = None


@router.post("/check-in", response_model=CheckInResponse, status_code=status.HTTP_201_CREATED)
async def check_in(
    request: CheckInRequest,
    db: Session = Depends(get_db),
    credentials = Depends(security)
):
    user = get_current_user(db, credentials.credentials)
    
    instance = db.query(MeetingInstance).filter(
        MeetingInstance.id == uuid.UUID(request.instance_id),
        MeetingInstance.is_cancelled == False
    ).first()
    
    if not instance:
        raise HTTPException(status_code=404, detail="Meeting not found")
    
    location = instance.schedule.location
    acceptable_geohashes = set(location.acceptable_geohashes + [location.primary_geohash])
    
    if request.geohash not in acceptable_geohashes:
        raise HTTPException(status_code=403, detail="Location not acceptable")
    
    stamp_id = str(uuid.uuid4())
    server_challenge = secrets.token_urlsafe(32)
    # Pending stamp: checkout overwrites check-out fields and duration; placeholders satisfy NOT NULL.
    pending_out_ts = request.timestamp
    stamp = Stamp(
        id=uuid.UUID(stamp_id),
        user_id=user.id,
        instance_id=instance.id,
        check_in_geohash=request.geohash,
        check_in_timestamp=request.timestamp,
        check_in_signature=request.signature,
        check_out_geohash=request.geohash,
        check_out_timestamp=pending_out_ts,
        actual_duration_minutes=0,
        required_duration_minutes=instance.schedule.duration_minutes,
        is_duration_valid=False,
        check_out_signature="pending",
        user_commitment=request.commitment_hash,
        server_challenge_nonce=server_challenge,
        challenge_response="pending",
        validation_status="pending",
    )
    
    db.add(stamp)
    db.commit()
    
    check_out_deadline = instance.end_time
    
    return CheckInResponse(
        stamp_id=stamp_id,
        check_in_verified=True,
        check_out_deadline=check_out_deadline,
        required_geohashes=list(acceptable_geohashes),
        server_challenge=server_challenge
    )


@router.post("/check-out", response_model=CheckOutResponse)
async def check_out(
    request: CheckOutRequest,
    db: Session = Depends(get_db),
    credentials = Depends(security)
):
    user = get_current_user(db, credentials.credentials)
    
    stamp = db.query(Stamp).filter(
        Stamp.id == uuid.UUID(request.stamp_id),
        Stamp.user_id == user.id,
        Stamp.validation_status == "pending"
    ).first()
    
    if not stamp:
        raise HTTPException(status_code=404, detail="Stamp not found")
    
    instance = stamp.instance
    location = instance.schedule.location
    acceptable_geohashes = set(location.acceptable_geohashes + [location.primary_geohash])
    
    if request.geohash not in acceptable_geohashes:
        raise HTTPException(status_code=403, detail="Location not acceptable")
    
    commitment_hash = hashlib.sha256(request.commitment.encode()).hexdigest()
    if commitment_hash != stamp.user_commitment:
        raise HTTPException(status_code=403, detail="Invalid commitment")
    
    out_ts = _ensure_utc(request.timestamp)
    in_ts = _ensure_utc(stamp.check_in_timestamp)
    actual_duration = (out_ts - in_ts).total_seconds() / 60
    required_duration = instance.schedule.duration_minutes * 0.8
    is_duration_valid = actual_duration >= required_duration
    
    stamp.check_out_geohash = request.geohash
    stamp.check_out_timestamp = out_ts
    stamp.check_out_signature = request.signature
    stamp.challenge_response = request.challenge_response
    stamp.actual_duration_minutes = int(actual_duration)
    stamp.is_duration_valid = is_duration_valid
    stamp.validation_status = "verified" if is_duration_valid else "rejected"
    stamp.validation_timestamp = datetime.now(timezone.utc)
    
    db.commit()
    
    qr_payload = ""
    if is_duration_valid:
        qr_payload = crypto.qr.generate_qr_payload(
            stamp_id=str(stamp.id),
            user_commitment=stamp.user_commitment,
            geohash_proof=request.geohash,
            duration_verified=int(actual_duration)
        )
    
    return CheckOutResponse(
        stamp_id=str(stamp.id),
        status="verified" if is_duration_valid else "rejected",
        duration_minutes=int(actual_duration),
        qr_payload=qr_payload
    )


@router.post("/verify", response_model=StampVerificationResponse)
async def verify_stamp(
    request: StampVerificationRequest,
    db: Session = Depends(get_db)
):
    token_payload = crypto.qr.verify_qr_payload(request.qr_payload)
    
    if not token_payload:
        return StampVerificationResponse(valid=False, error="Invalid QR payload")
    
    stamp = db.query(Stamp).filter(
        Stamp.id == uuid.UUID(token_payload["stamp_id"]),
        Stamp.validation_status == "verified"
    ).first()
    
    if not stamp:
        return StampVerificationResponse(valid=False, error="Stamp not found")

    # Bind signed JWT to persisted geo + commitment (prevents QR replay with another stamp or location).
    if token_payload.get("geohash_proof") != stamp.check_out_geohash:
        return StampVerificationResponse(valid=False, error="Geohash proof mismatch")
    if token_payload.get("user_commitment") != stamp.user_commitment:
        return StampVerificationResponse(valid=False, error="Commitment mismatch")
    
    return StampVerificationResponse(
        valid=True,
        stamp_id=str(stamp.id)
    )
