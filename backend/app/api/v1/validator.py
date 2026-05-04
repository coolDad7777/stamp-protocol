from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import date
import uuid
import hashlib

from app.db.session import get_db
from app.models.user import User
from app.models.meeting import MeetingInstance
from app.models.stamp import Stamp
from app.core.crypto import crypto


router = APIRouter()


class QuickScanResponse(BaseModel):
    valid: bool
    error: Optional[str] = None


@router.post("/quick-scan", response_model=QuickScanResponse)
async def quick_scan(
    qr_payload: str = Query(...),
    jurisdiction: str = Query(...),
    db: Session = Depends(get_db)
):
    token_payload = crypto.qr.verify_qr_payload(qr_payload)
    
    if not token_payload:
        return QuickScanResponse(valid=False, error="Invalid QR code")
    
    stamp = db.query(Stamp).filter(
        Stamp.id == uuid.UUID(token_payload["stamp_id"]),
        Stamp.validation_status == "verified"
    ).first()
    
    if not stamp:
        return QuickScanResponse(valid=False, error="Stamp not found")

    if token_payload.get("geohash_proof") != stamp.check_out_geohash:
        return QuickScanResponse(valid=False, error="Geohash proof mismatch")
    if token_payload.get("user_commitment") != stamp.user_commitment:
        return QuickScanResponse(valid=False, error="Commitment mismatch")
    
    user = db.query(User).filter(
        User.id == stamp.user_id,
        User.jurisdiction_id == jurisdiction
    ).first()
    
    if not user:
        return QuickScanResponse(valid=False, error="User not in jurisdiction")
    
    return QuickScanResponse(valid=True)


class ComplianceDashboard(BaseModel):
    total_users: int
    compliant_users: int
    non_compliant_users: int
    average_compliance_rate: float
    total_stamps_verified: int
    period: str


@router.get("/dashboard", response_model=ComplianceDashboard)
async def get_dashboard(
    jurisdiction: str = Query(...),
    period_start: Optional[date] = None,
    period_end: Optional[date] = None,
    db: Session = Depends(get_db)
):
    from datetime import timedelta
    
    if not period_start:
        period_start = date.today().replace(day=1)
    if not period_end:
        period_end = date.today()
    
    total_users = db.query(User).filter(
        User.jurisdiction_id == jurisdiction
    ).count()
    
    stamps_in_period = db.query(Stamp).join(MeetingInstance).join(User).filter(
        User.jurisdiction_id == jurisdiction,
        func.date(Stamp.check_in_timestamp).between(period_start, period_end),
        Stamp.validation_status == "verified"
    ).all()
    
    user_stamp_counts = {}
    for stamp in stamps_in_period:
        user_id = str(stamp.user_id)
        user_stamp_counts[user_id] = user_stamp_counts.get(user_id, 0) + 1
    
    required_attendances = 4
    compliant = sum(1 for count in user_stamp_counts.values() if count >= required_attendances)
    non_compliant = sum(1 for count in user_stamp_counts.values() if count < required_attendances * 0.75)
    
    total_rates = sum(min(count / required_attendances * 100, 100) for count in user_stamp_counts.values())
    avg_rate = total_rates / len(user_stamp_counts) if user_stamp_counts else 0
    
    return ComplianceDashboard(
        total_users=total_users,
        compliant_users=compliant,
        non_compliant_users=non_compliant,
        average_compliance_rate=round(avg_rate, 1),
        total_stamps_verified=len(stamps_in_period),
        period=f"{period_start} to {period_end}"
    )
