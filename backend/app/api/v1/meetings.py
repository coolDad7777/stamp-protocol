from datetime import datetime, time, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from pydantic import BaseModel, Field

from ...db.session import get_db_session_dep
from ...core.crypto import GeohashCrypto
from ...models.meeting import Meeting, MeetingSchedule, MeetingInstance
from ...models.user import User
from ..deps import get_current_user


router = APIRouter()


class MeetingResponse(BaseModel):
    id: str = Field(..., description="Meeting ID")
    name: str = Field(..., description="Meeting name")
    description: Optional[str] = Field(None, description="Meeting description")
    meeting_type: Optional[str] = Field(None, description="Meeting type (AA, NA, etc.)")
    address: Optional[str] = Field(None, description="Meeting address")
    latitude: Optional[float] = Field(None, description="Latitude")
    longitude: Optional[float] = Field(None, description="Longitude")
    geohash: Optional[str] = Field(None, description="Location geohash")
    is_virtual: bool = Field(False, description="Is virtual meeting")
    is_active: bool = Field(True, description="Is meeting active")


class MeetingInstanceResponse(BaseModel):
    id: str = Field(..., description="Instance ID")
    meeting_id: str = Field(..., description="Meeting ID")
    start_time: datetime = Field(..., description="Start time")
    end_time: datetime = Field(..., description="End time")
    latitude: Optional[float] = Field(None, description="Latitude")
    longitude: Optional[float] = Field(None, description="Longitude")
    is_virtual: bool = Field(False, description="Is virtual instance")
    virtual_link: Optional[str] = Field(None, description="Virtual meeting link")
    is_cancelled: bool = Field(False, description="Is instance cancelled")


class NearbyMeetingsRequest(BaseModel):
    latitude: float = Field(..., description="Current latitude")
    longitude: float = Field(..., description="Current longitude")
    radius_km: float = Field(5.0, description="Search radius in kilometers")
    meeting_type: Optional[str] = Field(None, description="Filter by meeting type")
    language: Optional[str] = Field(None, description="Filter by language")
    start_time: Optional[datetime] = Field(None, description="Filter by start time")
    end_time: Optional[datetime] = Field(None, description="Filter by end time")


@router.get("/", response_model=List[MeetingResponse])
async def list_meetings(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    meeting_type: Optional[str] = None,
    language: Optional[str] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db_session_dep),
):
    """List meetings with optional filters"""

    query = db.query(Meeting)

    # Apply filters
    if meeting_type:
        query = query.filter(Meeting.meeting_type == meeting_type)

    if language:
        query = query.filter(Meeting.language == language)

    if is_active is not None:
        query = query.filter(Meeting.is_active == is_active)

    # Only show public meetings
    query = query.filter(Meeting.is_public == True)

    meetings = query.offset(skip).limit(limit).all()

    return [
        MeetingResponse(
            id=str(meeting.id),
            name=meeting.name,
            description=meeting.description,
            meeting_type=meeting.meeting_type,
            address=meeting.address,
            latitude=meeting.latitude,
            longitude=meeting.longitude,
            geohash=meeting.geohash,
            is_virtual=False,  # TODO: Determine from schedules
            is_active=meeting.is_active,
        )
        for meeting in meetings
    ]


@router.get("/nearby", response_model=List[MeetingInstanceResponse])
async def get_nearby_meetings(
    latitude: float = Query(..., description="Latitude"),
    longitude: float = Query(..., description="Longitude"),
    radius_km: float = Query(5.0, description="Radius in km"),
    meeting_type: Optional[str] = Query(None, description="Meeting type filter"),
    start_time: Optional[datetime] = Query(None, description="Start time filter"),
    end_time: Optional[datetime] = Query(None, description="End time filter"),
    db: Session = Depends(get_db_session_dep),
):
    """Get nearby meeting instances"""

    # Calculate geohash for location-based search
    geohash_crypto = GeohashCrypto()
    center_geohash = geohash_crypto.encode(latitude, longitude)

    # Get current time
    now = datetime.utcnow()

    # Build query for meeting instances
    query = (
        db.query(MeetingInstance)
        .join(Meeting, MeetingInstance.meeting_id == Meeting.id)
        .filter(
            MeetingInstance.is_cancelled == False,
            Meeting.is_active == True,
            Meeting.is_public == True,
        )
    )

    # Apply time filters
    if start_time:
        query = query.filter(MeetingInstance.start_time >= start_time)
    else:
        # Default: show meetings starting soon or ongoing
        query = query.filter(
            MeetingInstance.end_time
            >= now - timedelta(hours=1)  # Include recent meetings
        )

    if end_time:
        query = query.filter(MeetingInstance.end_time <= end_time)

    if meeting_type:
        query = query.filter(Meeting.meeting_type == meeting_type)

    # Apply location filter using geohash prefix
    # This is a simplified approach - in production, use proper spatial queries
    if center_geohash:
        geohash_prefix = center_geohash[:5]  # ~2.4km accuracy
        query = query.filter(
            or_(
                MeetingInstance.geohash.like(f"{geohash_prefix}%"),
                Meeting.geohash.like(f"{geohash_prefix}%"),
            )
        )

    instances = query.order_by(MeetingInstance.start_time).all()

    return [
        MeetingInstanceResponse(
            id=str(instance.id),
            meeting_id=str(instance.meeting_id),
            start_time=instance.start_time,
            end_time=instance.end_time,
            latitude=instance.latitude,
            longitude=instance.longitude,
            is_virtual=instance.is_virtual,
            virtual_link=instance.virtual_link,
            is_cancelled=instance.is_cancelled,
        )
        for instance in instances
    ]


@router.get("/{meeting_id}", response_model=MeetingResponse)
async def get_meeting(meeting_id: str, db: Session = Depends(get_db_session_dep)):
    """Get meeting details"""

    meeting = (
        db.query(Meeting)
        .filter(
            Meeting.id == meeting_id,
            Meeting.is_active == True,
            Meeting.is_public == True,
        )
        .first()
    )

    if not meeting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Meeting not found"
        )

    return MeetingResponse(
        id=str(meeting.id),
        name=meeting.name,
        description=meeting.description,
        meeting_type=meeting.meeting_type,
        address=meeting.address,
        latitude=meeting.latitude,
        longitude=meeting.longitude,
        geohash=meeting.geohash,
        is_virtual=False,  # TODO: Determine from schedules
        is_active=meeting.is_active,
    )


@router.get("/{meeting_id}/instances", response_model=List[MeetingInstanceResponse])
async def get_meeting_instances(
    meeting_id: str,
    start_date: Optional[datetime] = Query(None, description="Start date"),
    end_date: Optional[datetime] = Query(None, description="End date"),
    db: Session = Depends(get_db_session_dep),
):
    """Get instances for a specific meeting"""

    # Verify meeting exists and is public
    meeting = (
        db.query(Meeting)
        .filter(
            Meeting.id == meeting_id,
            Meeting.is_active == True,
            Meeting.is_public == True,
        )
        .first()
    )

    if not meeting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Meeting not found"
        )

    # Query instances
    query = db.query(MeetingInstance).filter(
        MeetingInstance.meeting_id == meeting_id, MeetingInstance.is_cancelled == False
    )

    if start_date:
        query = query.filter(MeetingInstance.start_time >= start_date)

    if end_date:
        query = query.filter(MeetingInstance.end_time <= end_date)

    instances = query.order_by(MeetingInstance.start_time).all()

    return [
        MeetingInstanceResponse(
            id=str(instance.id),
            meeting_id=str(instance.meeting_id),
            start_time=instance.start_time,
            end_time=instance.end_time,
            latitude=instance.latitude,
            longitude=instance.longitude,
            is_virtual=instance.is_virtual,
            virtual_link=instance.virtual_link,
            is_cancelled=instance.is_cancelled,
        )
        for instance in instances
    ]


@router.post("/{meeting_id}/check-in")
async def check_in_to_meeting(
    meeting_id: str,
    latitude: float = Query(..., description="Current latitude"),
    longitude: float = Query(..., description="Current longitude"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session_dep),
):
    """Check into a meeting (creates a meeting instance if needed)"""

    # Find the meeting
    meeting = (
        db.query(Meeting)
        .filter(Meeting.id == meeting_id, Meeting.is_active == True)
        .first()
    )

    if not meeting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Meeting not found"
        )

    # Find or create meeting instance for current time
    now = datetime.utcnow()

    # Look for existing instance around this time
    instance = (
        db.query(MeetingInstance)
        .filter(
            MeetingInstance.meeting_id == meeting_id,
            MeetingInstance.start_time <= now,
            MeetingInstance.end_time >= now,
            MeetingInstance.is_cancelled == False,
        )
        .first()
    )

    if not instance:
        # Create a new instance
        instance = MeetingInstance(
            meeting_id=meeting_id,
            start_time=now,
            end_time=now + timedelta(hours=1),  # Default 1 hour
            latitude=meeting.latitude,
            longitude=meeting.longitude,
            geohash=meeting.geohash,
            is_virtual=False,
        )
        db.add(instance)
        db.commit()
        db.refresh(instance)

    return {
        "message": "Checked in successfully",
        "user_id": str(current_user.id),
        "instance_id": str(instance.id),
        "meeting_name": meeting.name,
        "start_time": instance.start_time,
        "end_time": instance.end_time,
    }
