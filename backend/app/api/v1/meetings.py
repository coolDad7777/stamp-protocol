from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List

from app.db.session import get_db
from app.models.meeting import MeetingInstance, MeetingLocation


router = APIRouter()


class MeetingResponse(BaseModel):
    instance_id: str
    meeting_name: str
    facility_name: str
    acceptable_geohashes: List[str]
    start_time: str
    end_time: str
    duration_minutes: int


@router.get("/nearby", response_model=List[MeetingResponse])
async def get_nearby_meetings(
    geohash: str = Query(..., min_length=7, max_length=7),
    radius_km: int = Query(5, ge=1, le=20),
    db: Session = Depends(get_db)
):
    instances = db.query(MeetingInstance).filter(
        MeetingInstance.is_cancelled == False
    ).limit(10).all()
    
    results = []
    for instance in instances:
        location = instance.schedule.location
        results.append(MeetingResponse(
            instance_id=str(instance.id),
            meeting_name=instance.schedule.meeting_name,
            facility_name=location.facility_name,
            acceptable_geohashes=location.acceptable_geohashes + [location.primary_geohash],
            start_time=instance.start_time.isoformat(),
            end_time=instance.end_time.isoformat(),
            duration_minutes=instance.schedule.duration_minutes
        ))
    
    return results
