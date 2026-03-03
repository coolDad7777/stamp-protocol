"""
Stamp endpoints: generate, validate, check-out, get details.

All write endpoints and the detail view require a valid Bearer token.
"""
import base64
import hashlib
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from ...db.session import get_db_session_dep
from ...core.security import create_stamp_token, verify_stamp_token
from ...core.crypto import GeohashCrypto, StampSigner
from ...core.config import settings
from ...models.meeting import Meeting, MeetingInstance
from ...models.stamp import Stamp
from ...models.user import User, SponsorRelationship
from ..deps import get_current_user


router = APIRouter()


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class StampRequest(BaseModel):
    meeting_instance_id: str = Field(..., description="Meeting instance ID")
    latitude: float = Field(..., description="Current latitude")
    longitude: float = Field(..., description="Current longitude")
    device_id: Optional[str] = Field(None, description="Device identifier")


class StampResponse(BaseModel):
    stamp_token: str = Field(..., description="Encrypted stamp token")
    expires_at: datetime = Field(..., description="Token expiration time")
    meeting_name: str = Field(..., description="Meeting name")
    geohash: str = Field(..., description="Location geohash")


class StampValidationRequest(BaseModel):
    stamp_token: str = Field(..., description="Stamp token to validate")
    latitude: Optional[float] = Field(None, description="Validation latitude")
    longitude: Optional[float] = Field(None, description="Validation longitude")


class StampValidationResponse(BaseModel):
    is_valid: bool = Field(..., description="Validation result")
    meeting_id: str = Field(..., description="Meeting ID")
    user_id: str = Field(..., description="User ID")
    expires_at: datetime = Field(..., description="Expiration time")
    location_match: Optional[bool] = Field(None, description="Location match result")
    time_match: bool = Field(..., description="Time validity")


class CheckOutRequest(BaseModel):
    meeting_instance_id: str = Field(..., description="Meeting instance ID")
    latitude: Optional[float] = Field(None, description="Current latitude")
    longitude: Optional[float] = Field(None, description="Current longitude")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _build_stamp_signer() -> StampSigner:
    """Instantiate a StampSigner from the configured STAMP_PRIVATE_KEY."""
    private_key_bytes = base64.urlsafe_b64decode(settings.STAMP_PRIVATE_KEY)
    return StampSigner(private_key_bytes)


def _public_key_hash() -> str:
    """Return a hex SHA-256 hash of the stamp public key bytes."""
    public_key_bytes = base64.urlsafe_b64decode(settings.STAMP_PUBLIC_KEY)
    return hashlib.sha256(public_key_bytes).hexdigest()


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/generate", response_model=StampResponse)
async def generate_stamp(
    request: StampRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session_dep),
):
    """
    Generate a cryptographically signed stamp token for meeting attendance.

    The authenticated user is the stamp owner — no client-supplied user_id
    is accepted.  The stamp token and a detached Ed25519 signature are both
    stored so sponsors can independently verify authenticity later.
    """
    # Verify meeting instance exists and is not cancelled
    meeting_instance = (
        db.query(MeetingInstance)
        .filter(
            MeetingInstance.id == request.meeting_instance_id,
            MeetingInstance.is_cancelled == False,
        )
        .first()
    )

    if not meeting_instance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Meeting instance not found or cancelled",
        )

    # Confirm the meeting is currently in session
    now = datetime.utcnow()
    if not (meeting_instance.start_time <= now <= meeting_instance.end_time):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Meeting is not currently in session",
        )

    # Encode the user's current location as a geohash
    geohash_crypto = GeohashCrypto()
    geohash = geohash_crypto.encode(request.latitude, request.longitude)

    # Proximity check when the meeting has a registered geohash
    if meeting_instance.geohash:
        if not geohash_crypto.is_within_precision(
            geohash, meeting_instance.geohash, tolerance=1
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Not within meeting location proximity",
            )

    # Build the stamp token (signed payload in base64url.base64url format)
    expires_at = meeting_instance.end_time
    stamp_token = create_stamp_token(
        meeting_id=str(meeting_instance.meeting_id),
        user_id=str(current_user.id),
        geohash=geohash,
        expires_at=expires_at,
    )

    # Compute SHA-256 of the token for fast indexed lookups
    token_hash = hashlib.sha256(stamp_token.encode()).hexdigest()

    # Produce a separate Ed25519 signature over the full token string so the
    # stamp record itself is cryptographically bound to this server's key pair.
    signer = _build_stamp_signer()
    signature = signer.sign_base64(stamp_token)
    pub_key_hash = _public_key_hash()

    # Prevent duplicate stamps for the same user + instance
    existing = (
        db.query(Stamp)
        .filter(
            Stamp.meeting_instance_id == request.meeting_instance_id,
            Stamp.user_id == str(current_user.id),
            Stamp.is_valid == True,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Active stamp already exists for this meeting instance",
        )

    stamp = Stamp(
        token=stamp_token,
        token_hash=token_hash,
        meeting_instance_id=request.meeting_instance_id,
        user_id=str(current_user.id),
        check_in_time=now,
        check_in_geohash=geohash,
        device_id=request.device_id,
        signature=signature,
        public_key_hash=pub_key_hash,
    )

    db.add(stamp)
    db.commit()

    # Resolve meeting name for the response
    meeting = db.query(Meeting).filter(Meeting.id == meeting_instance.meeting_id).first()
    meeting_name = meeting.name if meeting else ""

    return StampResponse(
        stamp_token=stamp_token,
        expires_at=expires_at,
        meeting_name=meeting_name,
        geohash=geohash,
    )


@router.post("/validate", response_model=StampValidationResponse)
async def validate_stamp(
    request: StampValidationRequest,
    db: Session = Depends(get_db_session_dep),
):
    """
    Validate a stamp token.

    This is intentionally unauthenticated so sponsors can hand a QR-code
    reader to any device for quick verification without requiring a login.
    The response reveals only what is encoded in the token itself — no PII.
    """
    try:
        stamp_data = verify_stamp_token(request.stamp_token)

        stamp = (
            db.query(Stamp)
            .filter(Stamp.token == request.stamp_token, Stamp.is_valid == True)
            .first()
        )

        if not stamp:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Stamp not found or invalidated",
            )

        now = datetime.utcnow()
        if stamp_data["expires_at"].replace(tzinfo=None) < now:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Stamp has expired"
            )

        location_match = None
        if request.latitude is not None and request.longitude is not None:
            geohash_crypto = GeohashCrypto()
            current_geohash = geohash_crypto.encode(request.latitude, request.longitude)
            location_match = geohash_crypto.is_within_precision(
                current_geohash, stamp_data["geohash"], tolerance=1
            )

        return StampValidationResponse(
            is_valid=True,
            meeting_id=stamp_data["meeting_id"],
            user_id=stamp_data["user_id"],
            expires_at=stamp_data["expires_at"],
            location_match=location_match,
            time_match=True,
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Stamp validation failed: {str(e)}",
        )


@router.post("/check-out")
async def check_out_stamp(
    request: CheckOutRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session_dep),
):
    """
    Record check-out time for the authenticated user's active stamp.
    """
    stamp = (
        db.query(Stamp)
        .filter(
            Stamp.meeting_instance_id == request.meeting_instance_id,
            Stamp.user_id == str(current_user.id),
            Stamp.is_valid == True,
            Stamp.check_out_time == None,
        )
        .first()
    )

    if not stamp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active stamp found for this meeting instance",
        )

    stamp.check_out_time = datetime.utcnow()

    if request.latitude is not None and request.longitude is not None:
        geohash_crypto = GeohashCrypto()
        stamp.check_out_geohash = geohash_crypto.encode(
            request.latitude, request.longitude
        )

    db.commit()

    return {"message": "Successfully checked out", "stamp_id": str(stamp.id)}


@router.get("/{stamp_id}")
async def get_stamp_details(
    stamp_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session_dep),
):
    """
    Return stamp details.

    Access is permitted only to:
    - The stamp owner themselves, or
    - A sponsor who has an active SponsorRelationship with the stamp owner.
    """
    stamp = db.query(Stamp).filter(Stamp.id == stamp_id).first()

    if not stamp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Stamp not found"
        )

    user_id_str = str(current_user.id)
    stamp_owner_id = str(stamp.user_id)

    # Allow the owner
    if user_id_str != stamp_owner_id:
        # Allow an active sponsor of the owner
        relationship = (
            db.query(SponsorRelationship)
            .filter(
                SponsorRelationship.sponsor_id == str(current_user.id),
                SponsorRelationship.sponsee_id == stamp_owner_id,
                SponsorRelationship.is_active == True,
            )
            .first()
        )

        if not relationship:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: you are not the stamp owner or an active sponsor",
            )

    return {
        "id": str(stamp.id),
        "meeting_instance_id": str(stamp.meeting_instance_id),
        "user_id": stamp_owner_id,
        "check_in_time": stamp.check_in_time,
        "check_out_time": stamp.check_out_time,
        "is_valid": stamp.is_valid,
        "signature": stamp.signature,
        "public_key_hash": stamp.public_key_hash,
    }
