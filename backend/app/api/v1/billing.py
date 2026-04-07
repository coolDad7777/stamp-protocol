"""
Billing API — create billing records, anchor batches to blockchain,
generate reports, and verify Merkle proofs.

All endpoints require a valid treatment center API key (Bearer token).
"""

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.v1.treatment_centers import _get_treatment_center
from app.db.base import get_db
from app.models.billing import BillingRecord, BlockchainAnchor, TreatmentCenter, VALID_CPT_CODES
from app.services.billing_service import (
    create_billing_record,
    generate_billing_summary,
    verify_chain_integrity,
)
from app.services.blockchain_service import (
    anchor_records,
    get_merkle_proof,
    get_unanchored_records,
    verify_proof_locally,
)
from app.core.config import settings

router = APIRouter()


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class CreateBillingRecordRequest(BaseModel):
    enrollment_id: UUID
    stamp_id: UUID
    cpt_code: str = Field(..., description=f"Valid codes: {list(VALID_CPT_CODES.keys())}")
    units_billed: int = Field(1, ge=1, le=99)
    amount_billed: Optional[float] = Field(None, ge=0)
    payer_id: Optional[str] = Field(None, max_length=100)


class BillingRecordResponse(BaseModel):
    id: str
    enrollment_id: str
    stamp_id: str
    cpt_code: str
    cpt_description: str
    service_date: str
    service_duration_minutes: int
    units_billed: int
    amount_billed: Optional[float]
    billing_status: str
    record_hash: str
    chain_sequence: int
    anchor_id: Optional[str]
    created_at: str


class UpdateBillingStatusRequest(BaseModel):
    billing_status: str = Field(..., pattern=r"^(pending|submitted|paid|denied|appealing)$")
    claim_reference: Optional[str] = Field(None, max_length=100)
    amount_paid: Optional[float] = Field(None, ge=0)
    denial_reason: Optional[str] = None


class AnchorRequest(BaseModel):
    rpc_url: Optional[str] = Field(None, description="EVM JSON-RPC URL (Infura, Alchemy, etc.)")
    contract_address: Optional[str] = Field(None, description="Deployed StampBillingAnchor contract address")
    private_key: Optional[str] = Field(None, description="Signing key for on-chain tx (not stored)")
    network: str = Field("local", description="Network label: local, polygon, ethereum, base, sepolia, polygon_amoy")


class AnchorResponse(BaseModel):
    id: str
    merkle_root: str
    records_count: int
    network: str
    transaction_hash: Optional[str]
    block_number: Optional[int]
    anchored_at: str


class MerkleProofResponse(BaseModel):
    billing_record_id: str
    record_hash: str
    anchor_id: str
    merkle_root: str
    network: str
    transaction_hash: Optional[str]
    block_number: Optional[int]
    anchored_at: Optional[str]
    proof_steps: list[dict]
    leaf_index: int
    batch_size: int


class VerifyProofRequest(BaseModel):
    merkle_root: str
    record_hash: str
    proof_steps: list[dict]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _billing_record_to_response(r: BillingRecord) -> dict:
    return {
        "id": str(r.id),
        "enrollment_id": str(r.enrollment_id),
        "stamp_id": str(r.stamp_id),
        "cpt_code": r.cpt_code,
        "cpt_description": r.cpt_description,
        "service_date": r.service_date.isoformat(),
        "service_duration_minutes": r.service_duration_minutes,
        "units_billed": r.units_billed,
        "amount_billed": float(r.amount_billed) if r.amount_billed is not None else None,
        "billing_status": r.billing_status,
        "record_hash": r.record_hash,
        "chain_sequence": r.chain_sequence,
        "anchor_id": str(r.anchor_id) if r.anchor_id else None,
        "created_at": r.created_at.isoformat(),
    }


# ---------------------------------------------------------------------------
# Routes — Billing Records
# ---------------------------------------------------------------------------

@router.get("/cpt-codes")
def list_cpt_codes():
    """Return all supported CPT/HCPCS codes for treatment billing."""
    return [{"code": k, "description": v} for k, v in VALID_CPT_CODES.items()]


@router.post("/records", response_model=BillingRecordResponse, status_code=201)
def create_record(
    payload: CreateBillingRecordRequest,
    center: TreatmentCenter = Depends(_get_treatment_center),
    db: Session = Depends(get_db),
):
    """
    Create a billing record from a verified attendance stamp.

    The stamp must be in 'verified' status (completed check-in/check-out).
    The record is immediately chained to the previous record for this center.
    """
    try:
        record = create_billing_record(
            db,
            treatment_center_id=center.id,
            enrollment_id=payload.enrollment_id,
            stamp_id=payload.stamp_id,
            cpt_code=payload.cpt_code,
            units_billed=payload.units_billed,
            amount_billed=payload.amount_billed,
            payer_id=payload.payer_id,
        )
        db.commit()
        db.refresh(record)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return _billing_record_to_response(record)


@router.get("/records", response_model=list[BillingRecordResponse])
def list_records(
    billing_status: Optional[str] = Query(None, pattern=r"^(pending|submitted|paid|denied|appealing)$"),
    unanchored_only: bool = Query(False),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    center: TreatmentCenter = Depends(_get_treatment_center),
    db: Session = Depends(get_db),
):
    """List billing records for this treatment center."""
    q = db.query(BillingRecord).filter(BillingRecord.treatment_center_id == center.id)
    if billing_status:
        q = q.filter(BillingRecord.billing_status == billing_status)
    if unanchored_only:
        q = q.filter(BillingRecord.anchor_id == None)  # noqa: E711
    records = q.order_by(BillingRecord.chain_sequence.desc()).offset(offset).limit(limit).all()
    return [_billing_record_to_response(r) for r in records]


@router.get("/records/{record_id}", response_model=BillingRecordResponse)
def get_record(
    record_id: UUID,
    center: TreatmentCenter = Depends(_get_treatment_center),
    db: Session = Depends(get_db),
):
    record = db.query(BillingRecord).filter(
        BillingRecord.id == record_id,
        BillingRecord.treatment_center_id == center.id,
    ).first()
    if record is None:
        raise HTTPException(status_code=404, detail="Billing record not found")
    return _billing_record_to_response(record)


@router.patch("/records/{record_id}/status", response_model=BillingRecordResponse)
def update_record_status(
    record_id: UUID,
    payload: UpdateBillingStatusRequest,
    center: TreatmentCenter = Depends(_get_treatment_center),
    db: Session = Depends(get_db),
):
    """Update billing workflow status (e.g. mark as submitted or paid)."""
    record = db.query(BillingRecord).filter(
        BillingRecord.id == record_id,
        BillingRecord.treatment_center_id == center.id,
    ).first()
    if record is None:
        raise HTTPException(status_code=404, detail="Billing record not found")

    record.billing_status = payload.billing_status
    if payload.claim_reference:
        record.claim_reference = payload.claim_reference
    if payload.billing_status == "submitted":
        record.submitted_at = datetime.now(timezone.utc)
    if payload.billing_status == "paid":
        record.paid_at = datetime.now(timezone.utc)
        if payload.amount_paid is not None:
            record.amount_paid = payload.amount_paid
    if payload.denial_reason:
        record.denial_reason = payload.denial_reason

    db.commit()
    db.refresh(record)
    return _billing_record_to_response(record)


# ---------------------------------------------------------------------------
# Routes — Blockchain Anchoring
# ---------------------------------------------------------------------------

@router.post("/anchor", response_model=AnchorResponse, status_code=201)
def create_anchor(
    payload: AnchorRequest,
    center: TreatmentCenter = Depends(_get_treatment_center),
    db: Session = Depends(get_db),
):
    """
    Anchor all unanchored billing records to a Merkle root.

    Without RPC config → stores root locally (free, instant, still tamper-evident).
    With RPC + contract + key → also submits root to the blockchain (permanent, public).

    The returned merkle_root + individual proof_steps let any party verify
    a record's authenticity without seeing the rest of the batch.
    """
    unanchored = get_unanchored_records(db, center.id)
    if not unanchored:
        raise HTTPException(status_code=422, detail="No unanchored billing records to anchor")

    try:
        anchor = anchor_records(
            db,
            center.id,
            rpc_url=payload.rpc_url,
            contract_address=payload.contract_address,
            private_key=payload.private_key,
            network=payload.network,
        )
        db.commit()
        db.refresh(anchor)
    except (ValueError, ConnectionError) as e:
        raise HTTPException(status_code=422, detail=str(e))

    return {
        "id": str(anchor.id),
        "merkle_root": anchor.merkle_root,
        "records_count": anchor.records_count,
        "network": anchor.network,
        "transaction_hash": anchor.transaction_hash,
        "block_number": anchor.block_number,
        "anchored_at": anchor.anchored_at.isoformat(),
    }


@router.get("/anchors", response_model=list[AnchorResponse])
def list_anchors(
    center: TreatmentCenter = Depends(_get_treatment_center),
    db: Session = Depends(get_db),
):
    """List all blockchain anchors for this treatment center."""
    anchors = (
        db.query(BlockchainAnchor)
        .filter(BlockchainAnchor.treatment_center_id == center.id)
        .order_by(BlockchainAnchor.anchored_at.desc())
        .all()
    )
    return [
        {
            "id": str(a.id),
            "merkle_root": a.merkle_root,
            "records_count": a.records_count,
            "network": a.network,
            "transaction_hash": a.transaction_hash,
            "block_number": a.block_number,
            "anchored_at": a.anchored_at.isoformat(),
        }
        for a in anchors
    ]


@router.get("/records/{record_id}/proof", response_model=MerkleProofResponse)
def get_proof(
    record_id: UUID,
    center: TreatmentCenter = Depends(_get_treatment_center),
    db: Session = Depends(get_db),
):
    """
    Get the Merkle inclusion proof for a billing record.

    Share this with an insurer/auditor.  They can verify the record was in the
    anchored batch (and is unaltered) by running verify_proof independently.
    """
    # Ownership check
    record = db.query(BillingRecord).filter(
        BillingRecord.id == record_id,
        BillingRecord.treatment_center_id == center.id,
    ).first()
    if record is None:
        raise HTTPException(status_code=404, detail="Billing record not found")

    proof = get_merkle_proof(db, record_id)
    if proof is None:
        raise HTTPException(
            status_code=422,
            detail="Record has not been anchored yet. Call POST /billing/anchor first.",
        )
    return proof


@router.post("/verify-proof")
def verify_proof(payload: VerifyProofRequest):
    """
    Public endpoint — verify a Merkle proof without any authentication.

    Anyone (insurer, auditor, regulator) can call this to confirm a billing
    record was included in a specific anchored batch.
    """
    valid = verify_proof_locally(
        merkle_root=payload.merkle_root,
        record_hash=payload.record_hash,
        proof_steps=payload.proof_steps,
    )
    return {"valid": valid}


# ---------------------------------------------------------------------------
# Routes — Reports & Chain Integrity
# ---------------------------------------------------------------------------

@router.get("/reports/summary")
def billing_summary(
    period_start: datetime = Query(..., description="ISO 8601 datetime"),
    period_end: datetime = Query(..., description="ISO 8601 datetime"),
    center: TreatmentCenter = Depends(_get_treatment_center),
    db: Session = Depends(get_db),
):
    """
    Aggregate billing summary for the given period.

    Suitable for attaching to insurance claim submissions or internal reporting.
    """
    if period_end <= period_start:
        raise HTTPException(status_code=422, detail="period_end must be after period_start")
    return generate_billing_summary(db, center.id, period_start, period_end)


@router.get("/chain/verify")
def verify_chain(
    center: TreatmentCenter = Depends(_get_treatment_center),
    db: Session = Depends(get_db),
):
    """
    Walk the entire hash chain for this treatment center and report integrity.

    Returns {"valid": true, "records_checked": N} if all links are intact.
    Any tampering breaks the chain and exposes exactly which record was altered.
    """
    return verify_chain_integrity(db, center.id)
