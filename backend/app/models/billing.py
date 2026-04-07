from sqlalchemy import Column, String, DateTime, Integer, Boolean, Numeric, Text, ForeignKey, CheckConstraint, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid

from app.db.base import Base


# CPT codes relevant to substance use disorder / mental health treatment billing
VALID_CPT_CODES = {
    "H0001": "Alcohol and/or drug assessment",
    "H0004": "Behavioral health counseling, per 15 min",
    "H0005": "Alcohol/drug group counseling",
    "H0015": "Intensive outpatient treatment (IOP)",
    "H0020": "Methadone administration/service",
    "T1006": "Alcohol/substance abuse services, NOS",
    "90832": "Psychotherapy, 30 min",
    "90834": "Psychotherapy, 45 min",
    "90837": "Psychotherapy, 60 min",
    "90853": "Group psychotherapy",
    "99213": "Office visit, established patient, low complexity",
    "99214": "Office visit, established patient, moderate complexity",
}

BILLING_STATUS = ("pending", "submitted", "paid", "denied", "appealing")


class TreatmentCenter(Base):
    __tablename__ = "treatment_centers"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    license_number = Column(String(100), unique=True, nullable=False, index=True)
    npi_number = Column(String(10), index=True)          # National Provider Identifier
    street_address = Column(String(255), nullable=False)
    city = Column(String(100), nullable=False)
    state = Column(String(2), nullable=False)
    zip_code = Column(String(10), nullable=False)
    contact_email = Column(String(255), nullable=False)
    api_key_hash = Column(String(64), nullable=False, index=True)  # SHA256 of raw API key
    subscription_tier = Column(String(20), nullable=False, default="starter")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    enrollments = relationship("ClientEnrollment", back_populates="treatment_center", cascade="all, delete-orphan")
    billing_records = relationship("BillingRecord", back_populates="treatment_center", cascade="all, delete-orphan")
    blockchain_anchors = relationship("BlockchainAnchor", back_populates="treatment_center", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("subscription_tier IN ('starter','professional','enterprise')", name="valid_subscription_tier"),
        CheckConstraint("state ~ '^[A-Z]{2}$'", name="valid_state_code"),
    )


class ClientEnrollment(Base):
    """Links an anonymous user to a treatment center without storing PII."""
    __tablename__ = "client_enrollments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    treatment_center_id = Column(UUID(as_uuid=True), ForeignKey("treatment_centers.id"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    # Internal reference (e.g. chart number) stored hashed — never raw PII
    client_reference_hash = Column(String(64), nullable=False, index=True)
    program_type = Column(String(50), nullable=False)    # e.g. IOP, PHP, outpatient, MAT
    enrollment_date = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    discharge_date = Column(DateTime(timezone=True))
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    treatment_center = relationship("TreatmentCenter", back_populates="enrollments")
    user = relationship("User", back_populates="enrollments")
    billing_records = relationship("BillingRecord", back_populates="enrollment")

    __table_args__ = (
        Index("idx_enrollment_center_user", "treatment_center_id", "user_id"),
        CheckConstraint(
            "program_type IN ('IOP','PHP','outpatient','MAT','residential','sober_living','aftercare')",
            name="valid_program_type",
        ),
    )


class BillingRecord(Base):
    """
    One billing line item tied to a verified attendance stamp.

    Records are hash-chained: each record includes a SHA-256 of the previous
    record's canonical fields, forming a tamper-evident linked list per
    treatment center.  The chain root can be anchored on-chain via BlockchainAnchor.
    """
    __tablename__ = "billing_records"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    treatment_center_id = Column(UUID(as_uuid=True), ForeignKey("treatment_centers.id"), nullable=False, index=True)
    enrollment_id = Column(UUID(as_uuid=True), ForeignKey("client_enrollments.id"), nullable=False, index=True)
    stamp_id = Column(UUID(as_uuid=True), ForeignKey("stamps.id"), nullable=False, unique=True, index=True)

    # Clinical / billing fields
    cpt_code = Column(String(10), nullable=False)
    cpt_description = Column(String(255), nullable=False)
    service_date = Column(DateTime(timezone=True), nullable=False)
    service_duration_minutes = Column(Integer, nullable=False)
    units_billed = Column(Integer, nullable=False, default=1)
    amount_billed = Column(Numeric(10, 2))
    amount_paid = Column(Numeric(10, 2))
    payer_id = Column(String(100))           # Insurance payer identifier
    claim_reference = Column(String(100))   # Insurance claim number after submission

    # Workflow state
    billing_status = Column(String(20), nullable=False, default="pending", index=True)
    submitted_at = Column(DateTime(timezone=True))
    paid_at = Column(DateTime(timezone=True))
    denial_reason = Column(Text)

    # Tamper-evidence chain
    record_hash = Column(String(64), nullable=False, index=True)   # SHA-256 of this record's canonical fields
    prev_record_hash = Column(String(64))                          # SHA-256 of previous record (NULL for first)
    chain_sequence = Column(Integer, nullable=False, default=0)    # Monotonically increasing per treatment center

    # Which blockchain anchor batch this record belongs to (set when anchored)
    anchor_id = Column(UUID(as_uuid=True), ForeignKey("blockchain_anchors.id"), index=True)

    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    treatment_center = relationship("TreatmentCenter", back_populates="billing_records")
    enrollment = relationship("ClientEnrollment", back_populates="billing_records")
    stamp = relationship("Stamp", back_populates="billing_record")
    anchor = relationship("BlockchainAnchor", back_populates="billing_records")

    __table_args__ = (
        CheckConstraint(f"billing_status IN {BILLING_STATUS}", name="valid_billing_status"),
        CheckConstraint("service_duration_minutes > 0", name="positive_duration"),
        CheckConstraint("units_billed > 0", name="positive_units"),
        Index("idx_billing_center_date", "treatment_center_id", "service_date"),
        Index("idx_billing_chain", "treatment_center_id", "chain_sequence"),
    )


class BlockchainAnchor(Base):
    """
    Records a Merkle root of a batch of BillingRecords anchored on-chain.

    The Merkle tree is built from the record_hash of each BillingRecord in the
    batch.  The Merkle root is submitted to a smart contract on Ethereum/Polygon
    (or simulated locally when no RPC is configured).  Anyone holding a record
    hash + Merkle proof can verify the record existed in this batch without
    seeing other records.
    """
    __tablename__ = "blockchain_anchors"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    treatment_center_id = Column(UUID(as_uuid=True), ForeignKey("treatment_centers.id"), nullable=False, index=True)

    # Merkle tree fields
    merkle_root = Column(String(66), nullable=False, index=True)   # 0x-prefixed hex
    records_count = Column(Integer, nullable=False)
    leaf_hashes = Column(JSONB, nullable=False)                    # Ordered list of record_hash values in this batch

    # On-chain submission (null when anchored locally only)
    network = Column(String(50), nullable=False, default="local")  # "local", "polygon", "ethereum", "base"
    contract_address = Column(String(42))                          # 0x... EVM address
    transaction_hash = Column(String(66), index=True)              # 0x... tx hash
    block_number = Column(Integer)
    gas_used = Column(Integer)

    anchored_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    confirmed_at = Column(DateTime(timezone=True))                 # Set when tx has enough confirmations

    treatment_center = relationship("TreatmentCenter", back_populates="blockchain_anchors")
    billing_records = relationship("BillingRecord", back_populates="anchor")

    __table_args__ = (
        CheckConstraint(
            "network IN ('local','polygon','ethereum','base','sepolia','polygon_amoy')",
            name="valid_network",
        ),
    )
