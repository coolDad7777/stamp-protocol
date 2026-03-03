import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from ...db.session import get_db_session_dep
from ...models.stamp import Stamp, StampVerification, StampAuditLog
from ...models.user import User, SponsorRelationship
from ...models.meeting import MeetingInstance
from ..deps import get_current_user


router = APIRouter()


class VerificationRequest(BaseModel):
    stamp_token: str = Field(..., description="Stamp token to verify")
    verification_method: str = Field("manual", description="Verification method")
    verification_code: Optional[str] = Field(None, description="Verification code")
    notes: Optional[str] = Field(None, description="Verification notes")


class VerificationResponse(BaseModel):
    is_verified: bool = Field(..., description="Verification result")
    stamp_id: str = Field(..., description="Stamp ID")
    meeting_instance_id: str = Field(..., description="Meeting instance ID")
    check_in_time: datetime = Field(..., description="Check-in time")
    check_out_time: Optional[datetime] = Field(None, description="Check-out time")
    verification_score: int = Field(..., description="Confidence score (0-100)")
    verification_id: str = Field(..., description="Verification record ID")


class VerificationHistoryItem(BaseModel):
    id: str = Field(..., description="Verification ID")
    stamp_id: str = Field(..., description="Stamp ID")
    verification_method: str = Field(..., description="Method used")
    verification_score: int = Field(..., description="Confidence score")
    is_verified: bool = Field(..., description="Verification result")
    created_at: datetime = Field(..., description="Verification time")
    meeting_date: Optional[datetime] = Field(None, description="Meeting date")


def get_current_sponsor(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session_dep),
) -> str:
    """
    Require the requesting user to be an active sponsor.

    Returns the sponsor's user ID as a string on success.
    Raises HTTP 403 if the account is not marked as a sponsor.
    """
    if not current_user.is_sponsor:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sponsor access required",
        )
    return str(current_user.id)


@router.post("/verify", response_model=VerificationResponse)
async def verify_stamp(
    request: VerificationRequest,
    sponsor_id: str = Depends(get_current_sponsor),
    db: Session = Depends(get_db_session_dep),
):
    """Verify a stamp token (sponsor endpoint)"""

    try:
        # Find the stamp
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

        # Check if sponsor has relationship with sponsee
        relationship = (
            db.query(SponsorRelationship)
            .filter(
                SponsorRelationship.sponsor_id == sponsor_id,
                SponsorRelationship.sponsee_id == stamp.user_id,
                SponsorRelationship.is_active == True,
            )
            .first()
        )

        if not relationship:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No active sponsor relationship with sponsee",
            )

        # Calculate verification score
        verification_score = calculate_verification_score(stamp, request)

        # Evaluate geohash and time matches from real stamp data
        now_check = datetime.utcnow()

        # geohash_match: stamp was recorded at the meeting location
        geohash_match = bool(stamp.check_in_geohash)  # non-empty means location was captured

        # time_match: the stamp was created within a reasonable window of now
        days_since_checkin = (now_check - stamp.check_in_time).days
        time_match = days_since_checkin <= 30  # stamps older than 30 days are stale

        # Create verification record
        verification = StampVerification(
            stamp_id=stamp.id,
            sponsor_id=sponsor_id,
            verification_method=request.verification_method,
            verification_code=request.verification_code,
            geohash_match=geohash_match,
            time_match=time_match,
            duration_match=stamp.check_out_time is not None,
            is_verified=verification_score >= 70,  # Threshold
            verification_score=verification_score,
            verification_notes=request.notes,
            sponsee_consent=True,  # Consent is implicit via the sponsor relationship
            consent_recorded_at=datetime.utcnow(),
        )

        db.add(verification)

        # Update stamp if verified
        if verification.is_verified:
            stamp.verified_by_sponsor = sponsor_id
            stamp.verified_at = datetime.utcnow()
            stamp.verification_note = request.notes

        # Create audit log
        audit_log = StampAuditLog(
            stamp_id=stamp.id,
            action="verify",
            actor_id=sponsor_id,
            actor_type="sponsor",
            new_values=json.dumps({
                "verification_score": verification_score,
                "verification_method": request.verification_method,
                "is_verified": verification.is_verified,
            }),
        )

        db.add(audit_log)
        db.commit()
        db.refresh(verification)

        return VerificationResponse(
            is_verified=verification.is_verified,
            stamp_id=str(stamp.id),
            meeting_instance_id=str(stamp.meeting_instance_id),
            check_in_time=stamp.check_in_time,
            check_out_time=stamp.check_out_time,
            verification_score=verification_score,
            verification_id=str(verification.id),
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Verification failed: {str(e)}",
        )


@router.get("/history", response_model=List[VerificationHistoryItem])
async def get_verification_history(
    sponsee_id: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    sponsor_id: str = Depends(get_current_sponsor),
    db: Session = Depends(get_db_session_dep),
):
    """Get verification history for a sponsor"""

    query = (
        db.query(StampVerification)
        .join(Stamp, StampVerification.stamp_id == Stamp.id)
        .filter(StampVerification.sponsor_id == sponsor_id)
    )

    # Filter by sponsee if provided
    if sponsee_id:
        query = query.filter(Stamp.user_id == sponsee_id)

    # Filter by date
    if start_date:
        query = query.filter(StampVerification.created_at >= start_date)

    if end_date:
        query = query.filter(StampVerification.created_at <= end_date)

    verifications = query.order_by(StampVerification.created_at.desc()).all()

    # Collect stamp IDs so we can bulk-fetch check_in_time values
    stamp_ids = [v.stamp_id for v in verifications]
    stamps_by_id: Dict[str, Stamp] = {
        str(s.id): s
        for s in db.query(Stamp).filter(Stamp.id.in_(stamp_ids)).all()
    }

    return [
        VerificationHistoryItem(
            id=str(verification.id),
            stamp_id=str(verification.stamp_id),
            verification_method=verification.verification_method,
            verification_score=verification.verification_score,
            is_verified=verification.is_verified,
            created_at=verification.created_at,
            meeting_date=stamps_by_id[str(verification.stamp_id)].check_in_time
            if str(verification.stamp_id) in stamps_by_id
            else None,
        )
        for verification in verifications
    ]


@router.get("/relationships")
async def get_sponsor_relationships(
    sponsor_id: str = Depends(get_current_sponsor),
    db: Session = Depends(get_db_session_dep),
):
    """Get active sponsor relationships"""

    relationships = (
        db.query(SponsorRelationship)
        .filter(
            SponsorRelationship.sponsor_id == sponsor_id,
            SponsorRelationship.is_active == True,
        )
        .all()
    )

    # Get sponsee details
    result = []
    for relationship in relationships:
        sponsee = db.query(User).filter(User.id == relationship.sponsee_id).first()

        if sponsee:
            result.append(
                {
                    "relationship_id": str(relationship.id),
                    "sponsee_id": str(relationship.sponsee_id),
                    "sponsee_name": sponsee.full_name or sponsee.username,
                    "verified_at": relationship.verified_at,
                    "created_at": relationship.created_at,
                }
            )

    return result


@router.post("/relationships/{sponsee_id}/verify")
async def verify_sponsor_relationship(
    sponsee_id: str,
    verification_code: str,
    sponsor_id: str = Depends(get_current_sponsor),
    db: Session = Depends(get_db_session_dep),
):
    """Verify a sponsor relationship using a verification code"""

    relationship = (
        db.query(SponsorRelationship)
        .filter(
            SponsorRelationship.sponsor_id == sponsor_id,
            SponsorRelationship.sponsee_id == sponsee_id,
            SponsorRelationship.is_active == True,
        )
        .first()
    )

    if not relationship:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active sponsor relationship found",
        )

    # Check verification code
    if relationship.verification_code != verification_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid verification code"
        )

    # Update relationship
    relationship.verified_at = datetime.utcnow()
    relationship.verification_code = None  # Clear one-time code

    db.commit()

    return {"message": "Relationship verified successfully"}


def calculate_verification_score(stamp: Stamp, request: VerificationRequest) -> int:
    """Calculate verification confidence score (0-100)"""

    score = 0

    # Base score for valid stamp
    if stamp.is_valid:
        score += 30

    # Check-out completed
    if stamp.check_out_time:
        score += 20

    # Duration check (reasonable meeting duration)
    if stamp.check_out_time:
        duration = (stamp.check_out_time - stamp.check_in_time).total_seconds() / 60
        if 45 <= duration <= 120:  # 45 minutes to 2 hours
            score += 15

    # Verification method bonus
    if request.verification_method == "qrcode":
        score += 20
    elif request.verification_method == "manual":
        score += 10

    # Time recency (stamp from recent meeting)
    days_old = (datetime.utcnow() - stamp.check_in_time).days
    if days_old == 0:
        score += 15
    elif days_old <= 7:
        score += 10
    elif days_old <= 30:
        score += 5

    # Cap at 100
    return min(score, 100)
