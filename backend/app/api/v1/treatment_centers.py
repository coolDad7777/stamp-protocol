"""
Treatment center registration and client enrollment endpoints.

Authentication: Bearer token carrying the treatment center's API key.
The raw key is hashed on receipt and compared against stored hashes —
the plaintext key is never stored.
"""

import hashlib
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Header, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.models.billing import ClientEnrollment, TreatmentCenter
from app.models.user import User
from app.services.billing_service import generate_api_key, hash_api_key

router = APIRouter()


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class TreatmentCenterCreate(BaseModel):
    name: str = Field(..., max_length=255)
    license_number: str = Field(..., max_length=100)
    npi_number: Optional[str] = Field(None, max_length=10, pattern=r"^\d{10}$")
    street_address: str = Field(..., max_length=255)
    city: str = Field(..., max_length=100)
    state: str = Field(..., min_length=2, max_length=2, pattern=r"^[A-Z]{2}$")
    zip_code: str = Field(..., max_length=10)
    contact_email: EmailStr
    subscription_tier: str = Field("starter", pattern=r"^(starter|professional|enterprise)$")


class TreatmentCenterResponse(BaseModel):
    id: str
    name: str
    license_number: str
    npi_number: Optional[str]
    city: str
    state: str
    subscription_tier: str
    is_active: bool

    class Config:
        from_attributes = True


class TreatmentCenterCreatedResponse(TreatmentCenterResponse):
    api_key: str   # Only returned on creation; never again


class EnrollClientRequest(BaseModel):
    anonymous_id: str = Field(..., description="Client's anonymous_id from their STAMP user account")
    program_type: str = Field(..., pattern=r"^(IOP|PHP|outpatient|MAT|residential|sober_living|aftercare)$")
    client_reference_hash: str = Field(
        ...,
        max_length=64,
        description=(
            "SHA-256 of the treatment center's internal chart/client number. "
            "Never send the raw ID — hash it client-side before this call."
        ),
    )


class EnrollmentResponse(BaseModel):
    id: str
    treatment_center_id: str
    program_type: str
    enrollment_date: str
    is_active: bool

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Auth dependency
# ---------------------------------------------------------------------------

def _get_treatment_center(
    authorization: str = Header(..., description="Bearer <api_key>"),
    db: Session = Depends(get_db),
) -> TreatmentCenter:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token required")
    raw_key = authorization.removeprefix("Bearer ").strip()
    key_hash = hash_api_key(raw_key)
    center = db.query(TreatmentCenter).filter(
        TreatmentCenter.api_key_hash == key_hash,
        TreatmentCenter.is_active == True,
    ).first()
    if center is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or inactive API key")
    return center


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.post("/register", response_model=TreatmentCenterCreatedResponse, status_code=201)
def register_treatment_center(
    payload: TreatmentCenterCreate,
    db: Session = Depends(get_db),
):
    """
    Register a new treatment center.  Returns a one-time API key — store it securely.
    The raw key is never stored and cannot be recovered; generate a new one if lost.
    """
    existing = db.query(TreatmentCenter).filter(
        TreatmentCenter.license_number == payload.license_number
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="License number already registered")

    raw_key, key_hash = generate_api_key()
    center = TreatmentCenter(
        name=payload.name,
        license_number=payload.license_number,
        npi_number=payload.npi_number,
        street_address=payload.street_address,
        city=payload.city,
        state=payload.state,
        zip_code=payload.zip_code,
        contact_email=payload.contact_email,
        api_key_hash=key_hash,
        subscription_tier=payload.subscription_tier,
        is_active=True,
    )
    db.add(center)
    db.commit()
    db.refresh(center)

    return {
        "id": str(center.id),
        "name": center.name,
        "license_number": center.license_number,
        "npi_number": center.npi_number,
        "city": center.city,
        "state": center.state,
        "subscription_tier": center.subscription_tier,
        "is_active": center.is_active,
        "api_key": raw_key,
    }


@router.get("/me", response_model=TreatmentCenterResponse)
def get_my_center(center: TreatmentCenter = Depends(_get_treatment_center)):
    """Return profile for the authenticated treatment center."""
    return {
        "id": str(center.id),
        "name": center.name,
        "license_number": center.license_number,
        "npi_number": center.npi_number,
        "city": center.city,
        "state": center.state,
        "subscription_tier": center.subscription_tier,
        "is_active": center.is_active,
    }


@router.post("/clients/enroll", response_model=EnrollmentResponse, status_code=201)
def enroll_client(
    payload: EnrollClientRequest,
    center: TreatmentCenter = Depends(_get_treatment_center),
    db: Session = Depends(get_db),
):
    """
    Enroll a client in this treatment center's program.

    The client must already have a STAMP user account.  Pass their anonymous_id
    (available from the client's app) — no name, DOB, or SSN needed.
    """
    user = db.query(User).filter(User.anonymous_id == payload.anonymous_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="No STAMP user found with that anonymous_id")

    # Check for duplicate active enrollment in the same program
    existing = db.query(ClientEnrollment).filter(
        ClientEnrollment.treatment_center_id == center.id,
        ClientEnrollment.user_id == user.id,
        ClientEnrollment.program_type == payload.program_type,
        ClientEnrollment.is_active == True,
    ).first()
    if existing:
        raise HTTPException(
            status_code=409,
            detail=f"Client already has an active {payload.program_type} enrollment at this center",
        )

    enrollment = ClientEnrollment(
        treatment_center_id=center.id,
        user_id=user.id,
        client_reference_hash=payload.client_reference_hash,
        program_type=payload.program_type,
        is_active=True,
    )
    db.add(enrollment)
    db.commit()
    db.refresh(enrollment)

    return {
        "id": str(enrollment.id),
        "treatment_center_id": str(enrollment.treatment_center_id),
        "program_type": enrollment.program_type,
        "enrollment_date": enrollment.enrollment_date.isoformat(),
        "is_active": enrollment.is_active,
    }


@router.get("/clients", response_model=list[EnrollmentResponse])
def list_clients(
    active_only: bool = True,
    center: TreatmentCenter = Depends(_get_treatment_center),
    db: Session = Depends(get_db),
):
    """List all client enrollments for this treatment center."""
    q = db.query(ClientEnrollment).filter(
        ClientEnrollment.treatment_center_id == center.id
    )
    if active_only:
        q = q.filter(ClientEnrollment.is_active == True)
    enrollments = q.order_by(ClientEnrollment.enrollment_date.desc()).all()

    return [
        {
            "id": str(e.id),
            "treatment_center_id": str(e.treatment_center_id),
            "program_type": e.program_type,
            "enrollment_date": e.enrollment_date.isoformat(),
            "is_active": e.is_active,
        }
        for e in enrollments
    ]


@router.post("/clients/{enrollment_id}/discharge", response_model=EnrollmentResponse)
def discharge_client(
    enrollment_id: UUID,
    center: TreatmentCenter = Depends(_get_treatment_center),
    db: Session = Depends(get_db),
):
    """Mark a client enrollment as discharged (inactive)."""
    enrollment = db.query(ClientEnrollment).filter(
        ClientEnrollment.id == enrollment_id,
        ClientEnrollment.treatment_center_id == center.id,
    ).first()
    if enrollment is None:
        raise HTTPException(status_code=404, detail="Enrollment not found")
    if not enrollment.is_active:
        raise HTTPException(status_code=409, detail="Enrollment is already inactive")

    from datetime import datetime, timezone
    enrollment.is_active = False
    enrollment.discharge_date = datetime.now(timezone.utc)
    db.commit()
    db.refresh(enrollment)

    return {
        "id": str(enrollment.id),
        "treatment_center_id": str(enrollment.treatment_center_id),
        "program_type": enrollment.program_type,
        "enrollment_date": enrollment.enrollment_date.isoformat(),
        "is_active": enrollment.is_active,
    }
