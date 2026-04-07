"""billing_and_blockchain_anchoring

Revision ID: a1b2c3d4e5f6
Revises: 3b27dd155d20
Create Date: 2026-04-07

Adds:
  - treatment_centers
  - client_enrollments
  - blockchain_anchors
  - billing_records
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "3b27dd155d20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ------------------------------------------------------------------
    # treatment_centers
    # ------------------------------------------------------------------
    op.create_table(
        "treatment_centers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("license_number", sa.String(100), nullable=False, unique=True),
        sa.Column("npi_number", sa.String(10)),
        sa.Column("street_address", sa.String(255), nullable=False),
        sa.Column("city", sa.String(100), nullable=False),
        sa.Column("state", sa.String(2), nullable=False),
        sa.Column("zip_code", sa.String(10), nullable=False),
        sa.Column("contact_email", sa.String(255), nullable=False),
        sa.Column("api_key_hash", sa.String(64), nullable=False),
        sa.Column("subscription_tier", sa.String(20), nullable=False, server_default="starter"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "subscription_tier IN ('starter','professional','enterprise')",
            name="valid_subscription_tier",
        ),
        sa.CheckConstraint("state ~ '^[A-Z]{2}$'", name="valid_state_code"),
    )
    op.create_index("ix_treatment_centers_license_number", "treatment_centers", ["license_number"])
    op.create_index("ix_treatment_centers_api_key_hash", "treatment_centers", ["api_key_hash"])
    op.create_index("ix_treatment_centers_npi_number", "treatment_centers", ["npi_number"])

    # ------------------------------------------------------------------
    # client_enrollments
    # ------------------------------------------------------------------
    op.create_table(
        "client_enrollments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "treatment_center_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("treatment_centers.id"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("client_reference_hash", sa.String(64), nullable=False),
        sa.Column("program_type", sa.String(50), nullable=False),
        sa.Column("enrollment_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("discharge_date", sa.DateTime(timezone=True)),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "program_type IN ('IOP','PHP','outpatient','MAT','residential','sober_living','aftercare')",
            name="valid_program_type",
        ),
    )
    op.create_index("ix_client_enrollments_treatment_center_id", "client_enrollments", ["treatment_center_id"])
    op.create_index("ix_client_enrollments_user_id", "client_enrollments", ["user_id"])
    op.create_index("ix_client_enrollments_client_reference_hash", "client_enrollments", ["client_reference_hash"])
    op.create_index("ix_client_enrollments_is_active", "client_enrollments", ["is_active"])
    op.create_index(
        "idx_enrollment_center_user",
        "client_enrollments",
        ["treatment_center_id", "user_id"],
    )

    # ------------------------------------------------------------------
    # blockchain_anchors  (created before billing_records because of FK)
    # ------------------------------------------------------------------
    op.create_table(
        "blockchain_anchors",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "treatment_center_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("treatment_centers.id"),
            nullable=False,
        ),
        sa.Column("merkle_root", sa.String(66), nullable=False),
        sa.Column("records_count", sa.Integer(), nullable=False),
        sa.Column("leaf_hashes", postgresql.JSONB(), nullable=False),
        sa.Column("network", sa.String(50), nullable=False, server_default="local"),
        sa.Column("contract_address", sa.String(42)),
        sa.Column("transaction_hash", sa.String(66)),
        sa.Column("block_number", sa.Integer()),
        sa.Column("gas_used", sa.Integer()),
        sa.Column("anchored_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "network IN ('local','polygon','ethereum','base','sepolia','polygon_amoy')",
            name="valid_network",
        ),
    )
    op.create_index("ix_blockchain_anchors_treatment_center_id", "blockchain_anchors", ["treatment_center_id"])
    op.create_index("ix_blockchain_anchors_merkle_root", "blockchain_anchors", ["merkle_root"])
    op.create_index("ix_blockchain_anchors_transaction_hash", "blockchain_anchors", ["transaction_hash"])

    # ------------------------------------------------------------------
    # billing_records
    # ------------------------------------------------------------------
    op.create_table(
        "billing_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "treatment_center_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("treatment_centers.id"),
            nullable=False,
        ),
        sa.Column(
            "enrollment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("client_enrollments.id"),
            nullable=False,
        ),
        sa.Column(
            "stamp_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("stamps.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("cpt_code", sa.String(10), nullable=False),
        sa.Column("cpt_description", sa.String(255), nullable=False),
        sa.Column("service_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("service_duration_minutes", sa.Integer(), nullable=False),
        sa.Column("units_billed", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("amount_billed", sa.Numeric(10, 2)),
        sa.Column("amount_paid", sa.Numeric(10, 2)),
        sa.Column("payer_id", sa.String(100)),
        sa.Column("claim_reference", sa.String(100)),
        sa.Column("billing_status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("paid_at", sa.DateTime(timezone=True)),
        sa.Column("denial_reason", sa.Text()),
        sa.Column("record_hash", sa.String(64), nullable=False),
        sa.Column("prev_record_hash", sa.String(64)),
        sa.Column("chain_sequence", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "anchor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("blockchain_anchors.id"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "billing_status IN ('pending','submitted','paid','denied','appealing')",
            name="valid_billing_status",
        ),
        sa.CheckConstraint("service_duration_minutes > 0", name="positive_duration"),
        sa.CheckConstraint("units_billed > 0", name="positive_units"),
    )
    op.create_index("ix_billing_records_treatment_center_id", "billing_records", ["treatment_center_id"])
    op.create_index("ix_billing_records_enrollment_id", "billing_records", ["enrollment_id"])
    op.create_index("ix_billing_records_stamp_id", "billing_records", ["stamp_id"])
    op.create_index("ix_billing_records_billing_status", "billing_records", ["billing_status"])
    op.create_index("ix_billing_records_record_hash", "billing_records", ["record_hash"])
    op.create_index("ix_billing_records_anchor_id", "billing_records", ["anchor_id"])
    op.create_index(
        "idx_billing_center_date",
        "billing_records",
        ["treatment_center_id", "service_date"],
    )
    op.create_index(
        "idx_billing_chain",
        "billing_records",
        ["treatment_center_id", "chain_sequence"],
    )


def downgrade() -> None:
    op.drop_table("billing_records")
    op.drop_table("blockchain_anchors")
    op.drop_table("client_enrollments")
    op.drop_table("treatment_centers")
