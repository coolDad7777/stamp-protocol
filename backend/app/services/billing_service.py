"""
Billing service — creates hash-chained BillingRecords from verified Stamps.

Hash chain construction
-----------------------
Each BillingRecord stores:
  record_hash   = SHA-256( canonical_fields )
  prev_record_hash = record_hash of the previous record for this treatment center
                     (NULL for the first record)

canonical_fields is a deterministic UTF-8 string:
  "{treatment_center_id}|{enrollment_id}|{stamp_id}|{cpt_code}|{service_date_iso}|
   {service_duration_minutes}|{units_billed}|{prev_record_hash or 'GENESIS'}"

This means every record's hash commits to its content AND the entire prior chain,
so retroactively altering any record would invalidate every record that follows it.
"""

import hashlib
import secrets
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.billing import (
    BillingRecord,
    ClientEnrollment,
    TreatmentCenter,
    VALID_CPT_CODES,
)
from app.models.stamp import Stamp


def _canonical(
    treatment_center_id: str,
    enrollment_id: str,
    stamp_id: str,
    cpt_code: str,
    service_date: datetime,
    duration_minutes: int,
    units_billed: int,
    prev_hash: Optional[str],
) -> str:
    prev = prev_hash or "GENESIS"
    date_str = service_date.astimezone(timezone.utc).isoformat()
    return (
        f"{treatment_center_id}|{enrollment_id}|{stamp_id}|{cpt_code}|"
        f"{date_str}|{duration_minutes}|{units_billed}|{prev}"
    )


def _record_hash(canonical: str) -> str:
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _head_record(db: Session, treatment_center_id: UUID) -> Optional[BillingRecord]:
    """Return the most recent billing record for this treatment center (the chain head)."""
    return (
        db.query(BillingRecord)
        .filter(BillingRecord.treatment_center_id == treatment_center_id)
        .order_by(BillingRecord.chain_sequence.desc())
        .first()
    )


def create_billing_record(
    db: Session,
    *,
    treatment_center_id: UUID,
    enrollment_id: UUID,
    stamp_id: UUID,
    cpt_code: str,
    units_billed: int = 1,
    amount_billed: Optional[float] = None,
    payer_id: Optional[str] = None,
) -> BillingRecord:
    """
    Create a new BillingRecord chained to the previous record for this center.

    Raises ValueError if:
    - cpt_code is not in VALID_CPT_CODES
    - stamp is not verified
    - stamp already has a billing record
    - enrollment does not belong to this treatment center
    """
    if cpt_code not in VALID_CPT_CODES:
        raise ValueError(f"Invalid CPT code '{cpt_code}'. Must be one of: {list(VALID_CPT_CODES.keys())}")

    stamp: Optional[Stamp] = db.query(Stamp).filter(Stamp.id == stamp_id).first()
    if stamp is None:
        raise ValueError(f"Stamp {stamp_id} not found")
    if stamp.validation_status != "verified":
        raise ValueError(f"Stamp {stamp_id} is not verified (status={stamp.validation_status})")

    enrollment: Optional[ClientEnrollment] = db.query(ClientEnrollment).filter(
        ClientEnrollment.id == enrollment_id,
        ClientEnrollment.treatment_center_id == treatment_center_id,
        ClientEnrollment.is_active == True,
    ).first()
    if enrollment is None:
        raise ValueError(f"Active enrollment {enrollment_id} not found for this treatment center")

    # Prevent duplicate billing for the same stamp
    existing = db.query(BillingRecord).filter(BillingRecord.stamp_id == stamp_id).first()
    if existing is not None:
        raise ValueError(f"Stamp {stamp_id} has already been billed (record {existing.id})")

    head = _head_record(db, treatment_center_id)
    prev_hash = head.record_hash if head else None
    seq = (head.chain_sequence + 1) if head else 0

    canonical = _canonical(
        str(treatment_center_id),
        str(enrollment_id),
        str(stamp_id),
        cpt_code,
        stamp.check_in_timestamp,
        stamp.actual_duration_minutes,
        units_billed,
        prev_hash,
    )
    r_hash = _record_hash(canonical)

    record = BillingRecord(
        treatment_center_id=treatment_center_id,
        enrollment_id=enrollment_id,
        stamp_id=stamp_id,
        cpt_code=cpt_code,
        cpt_description=VALID_CPT_CODES[cpt_code],
        service_date=stamp.check_in_timestamp,
        service_duration_minutes=stamp.actual_duration_minutes,
        units_billed=units_billed,
        amount_billed=amount_billed,
        payer_id=payer_id,
        billing_status="pending",
        record_hash=r_hash,
        prev_record_hash=prev_hash,
        chain_sequence=seq,
    )
    db.add(record)
    db.flush()  # Get the UUID without committing yet
    return record


def verify_chain_integrity(db: Session, treatment_center_id: UUID) -> dict:
    """
    Walk the hash chain for a treatment center and verify every link.

    Returns {"valid": True, "records_checked": N}  or
            {"valid": False, "records_checked": N, "broken_at_sequence": K, "error": "..."}
    """
    records = (
        db.query(BillingRecord)
        .filter(BillingRecord.treatment_center_id == treatment_center_id)
        .order_by(BillingRecord.chain_sequence.asc())
        .all()
    )

    prev_hash: Optional[str] = None
    for record in records:
        canonical = _canonical(
            str(record.treatment_center_id),
            str(record.enrollment_id),
            str(record.stamp_id),
            record.cpt_code,
            record.service_date,
            record.service_duration_minutes,
            record.units_billed,
            prev_hash,
        )
        expected = _record_hash(canonical)
        if record.record_hash != expected:
            return {
                "valid": False,
                "records_checked": record.chain_sequence,
                "broken_at_sequence": record.chain_sequence,
                "error": f"Hash mismatch at sequence {record.chain_sequence}: "
                         f"stored={record.record_hash}, computed={expected}",
            }
        if record.prev_record_hash != prev_hash:
            return {
                "valid": False,
                "records_checked": record.chain_sequence,
                "broken_at_sequence": record.chain_sequence,
                "error": f"Broken chain link at sequence {record.chain_sequence}: "
                         f"stored prev={record.prev_record_hash}, expected={prev_hash}",
            }
        prev_hash = record.record_hash

    return {"valid": True, "records_checked": len(records)}


def generate_billing_summary(
    db: Session,
    treatment_center_id: UUID,
    period_start: datetime,
    period_end: datetime,
) -> dict:
    """Return a billing summary dict suitable for a report or insurance submission."""
    records = (
        db.query(BillingRecord)
        .filter(
            BillingRecord.treatment_center_id == treatment_center_id,
            BillingRecord.service_date >= period_start,
            BillingRecord.service_date <= period_end,
        )
        .order_by(BillingRecord.service_date.asc())
        .all()
    )

    total_billed = sum(float(r.amount_billed or 0) for r in records)
    total_paid = sum(float(r.amount_paid or 0) for r in records)

    by_cpt: dict[str, dict] = {}
    by_status: dict[str, int] = {}
    for r in records:
        by_cpt.setdefault(r.cpt_code, {"description": r.cpt_description, "count": 0, "total_minutes": 0})
        by_cpt[r.cpt_code]["count"] += 1
        by_cpt[r.cpt_code]["total_minutes"] += r.service_duration_minutes
        by_status[r.billing_status] = by_status.get(r.billing_status, 0) + 1

    return {
        "treatment_center_id": str(treatment_center_id),
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
        "total_records": len(records),
        "total_billed_usd": round(total_billed, 2),
        "total_paid_usd": round(total_paid, 2),
        "outstanding_usd": round(total_billed - total_paid, 2),
        "by_cpt_code": by_cpt,
        "by_status": by_status,
    }


def generate_api_key() -> tuple[str, str]:
    """
    Generate a new API key for a treatment center.
    Returns (raw_key, sha256_hash).  Store only the hash.
    """
    raw = "stmp_" + secrets.token_urlsafe(32)
    hashed = hashlib.sha256(raw.encode()).hexdigest()
    return raw, hashed


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode()).hexdigest()
