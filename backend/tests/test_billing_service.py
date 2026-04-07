"""
Unit tests for billing_service.py — hash chain construction and integrity checking.
These run against an in-memory SQLite DB and need no running server.
"""
import hashlib
import uuid
from datetime import datetime, timezone, timedelta

import pytest

from app.models.billing import TreatmentCenter, ClientEnrollment, BillingRecord
from app.models.meeting import MeetingInstance, MeetingLocation, MeetingSchedule
from app.models.stamp import Stamp
from app.models.user import User
from app.services.billing_service import (
    create_billing_record,
    generate_api_key,
    generate_billing_summary,
    hash_api_key,
    verify_chain_integrity,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def center(db_session):
    _, key_hash = generate_api_key()
    c = TreatmentCenter(
        name="Sunrise Recovery",
        license_number="LIC-001",
        street_address="1 Main St",
        city="Denver",
        state="CO",
        zip_code="80201",
        contact_email="admin@sunrise.example",
        api_key_hash=key_hash,
        subscription_tier="professional",
    )
    db_session.add(c)
    db_session.flush()
    return c


@pytest.fixture
def user(db_session):
    u = User(
        anonymous_id="A" * 32,
        device_public_key=b"\x00" * 32,
        device_fingerprint="fp" + "0" * 62,
        jurisdiction_id="CO",
    )
    db_session.add(u)
    db_session.flush()
    return u


@pytest.fixture
def location(db_session):
    loc = MeetingLocation(
        facility_name="Sunrise IOP",
        street_address="1 Main St",
        city="Denver",
        state="CO",
        zip_code="80201",
        primary_geohash="9xjp1xd",
        acceptable_geohashes=["9xjp1xd", "9xjp1xe"],
        verified_by="admin",
        verification_method="gps",
    )
    db_session.add(loc)
    db_session.flush()
    return loc


@pytest.fixture
def schedule(db_session, location):
    from datetime import time, date
    s = MeetingSchedule(
        location_id=location.id,
        meeting_name="Morning IOP",
        meeting_type="IOP",
        day_of_week=1,
        start_time=time(9, 0),
        duration_minutes=90,
        effective_start_date=date(2026, 1, 1),
        county_jurisdiction="Denver",
        approved_by="admin",
    )
    db_session.add(s)
    db_session.flush()
    return s


@pytest.fixture
def instance(db_session, schedule):
    import secrets
    now = datetime.now(timezone.utc)
    inst = MeetingInstance(
        schedule_id=schedule.id,
        meeting_date=now.date(),
        start_time=now,
        end_time=now + timedelta(hours=2),
        session_token=secrets.token_hex(16),
        meeting_salt=secrets.token_hex(16),
    )
    db_session.add(inst)
    db_session.flush()
    return inst


def _make_stamp(db_session, user, instance, *, minutes=90):
    """Create a verified stamp with the given actual duration."""
    now = datetime.now(timezone.utc)
    s = Stamp(
        user_id=user.id,
        instance_id=instance.id,
        check_in_geohash="9xjp1xd",
        check_in_timestamp=now - timedelta(minutes=minutes),
        check_out_geohash="9xjp1xd",
        check_out_timestamp=now,
        actual_duration_minutes=minutes,
        required_duration_minutes=90,
        is_duration_valid=True,
        check_in_signature="sig_in",
        check_out_signature="sig_out",
        user_commitment="a" * 64,
        server_challenge_nonce="b" * 64,
        challenge_response="c" * 64,
        validation_status="verified",
    )
    db_session.add(s)
    db_session.flush()
    return s


@pytest.fixture
def enrollment(db_session, center, user):
    e = ClientEnrollment(
        treatment_center_id=center.id,
        user_id=user.id,
        client_reference_hash="r" * 64,
        program_type="IOP",
        is_active=True,
    )
    db_session.add(e)
    db_session.flush()
    return e


# ---------------------------------------------------------------------------
# API key generation
# ---------------------------------------------------------------------------

class TestApiKeyGeneration:
    def test_raw_key_has_prefix(self):
        raw, _ = generate_api_key()
        assert raw.startswith("stmp_")

    def test_hash_is_64_chars(self):
        _, hashed = generate_api_key()
        assert len(hashed) == 64

    def test_two_keys_are_different(self):
        k1, _ = generate_api_key()
        k2, _ = generate_api_key()
        assert k1 != k2

    def test_hash_api_key_matches_sha256(self):
        raw, hashed = generate_api_key()
        assert hash_api_key(raw) == hashed


# ---------------------------------------------------------------------------
# create_billing_record — happy path
# ---------------------------------------------------------------------------

class TestCreateBillingRecord:
    def test_creates_record_successfully(self, db_session, center, enrollment, user, instance):
        stamp = _make_stamp(db_session, user, instance)
        record = create_billing_record(
            db_session,
            treatment_center_id=center.id,
            enrollment_id=enrollment.id,
            stamp_id=stamp.id,
            cpt_code="H0015",
        )
        assert record.id is not None
        assert record.cpt_code == "H0015"
        assert record.billing_status == "pending"
        assert record.chain_sequence == 0
        assert record.prev_record_hash is None  # first record

    def test_record_hash_is_64_hex_chars(self, db_session, center, enrollment, user, instance):
        stamp = _make_stamp(db_session, user, instance)
        record = create_billing_record(
            db_session,
            treatment_center_id=center.id,
            enrollment_id=enrollment.id,
            stamp_id=stamp.id,
            cpt_code="90853",
        )
        assert len(record.record_hash) == 64
        int(record.record_hash, 16)  # must be valid hex

    def test_second_record_chains_to_first(self, db_session, center, enrollment, user, instance):
        s1 = _make_stamp(db_session, user, instance)
        r1 = create_billing_record(
            db_session,
            treatment_center_id=center.id,
            enrollment_id=enrollment.id,
            stamp_id=s1.id,
            cpt_code="H0015",
        )
        db_session.flush()

        # Need a second stamp (different instance for real use, but uuid is enough for unit test)
        s2 = _make_stamp(db_session, user, instance, minutes=60)
        s2.user_commitment = "d" * 64  # make it unique
        db_session.flush()

        r2 = create_billing_record(
            db_session,
            treatment_center_id=center.id,
            enrollment_id=enrollment.id,
            stamp_id=s2.id,
            cpt_code="H0005",
        )
        assert r2.chain_sequence == 1
        assert r2.prev_record_hash == r1.record_hash

    def test_units_and_amount_stored(self, db_session, center, enrollment, user, instance):
        stamp = _make_stamp(db_session, user, instance)
        record = create_billing_record(
            db_session,
            treatment_center_id=center.id,
            enrollment_id=enrollment.id,
            stamp_id=stamp.id,
            cpt_code="H0015",
            units_billed=3,
            amount_billed=750.00,
            payer_id="BCBS001",
        )
        assert record.units_billed == 3
        assert float(record.amount_billed) == 750.00
        assert record.payer_id == "BCBS001"


# ---------------------------------------------------------------------------
# create_billing_record — error cases
# ---------------------------------------------------------------------------

class TestCreateBillingRecordErrors:
    def test_invalid_cpt_code_raises(self, db_session, center, enrollment, user, instance):
        stamp = _make_stamp(db_session, user, instance)
        with pytest.raises(ValueError, match="Invalid CPT code"):
            create_billing_record(
                db_session,
                treatment_center_id=center.id,
                enrollment_id=enrollment.id,
                stamp_id=stamp.id,
                cpt_code="BOGUS",
            )

    def test_unverified_stamp_raises(self, db_session, center, enrollment, user, instance):
        stamp = _make_stamp(db_session, user, instance)
        stamp.validation_status = "pending"
        db_session.flush()
        with pytest.raises(ValueError, match="not verified"):
            create_billing_record(
                db_session,
                treatment_center_id=center.id,
                enrollment_id=enrollment.id,
                stamp_id=stamp.id,
                cpt_code="H0015",
            )

    def test_duplicate_stamp_raises(self, db_session, center, enrollment, user, instance):
        stamp = _make_stamp(db_session, user, instance)
        create_billing_record(
            db_session,
            treatment_center_id=center.id,
            enrollment_id=enrollment.id,
            stamp_id=stamp.id,
            cpt_code="H0015",
        )
        db_session.flush()
        with pytest.raises(ValueError, match="already been billed"):
            create_billing_record(
                db_session,
                treatment_center_id=center.id,
                enrollment_id=enrollment.id,
                stamp_id=stamp.id,
                cpt_code="H0015",
            )

    def test_wrong_center_enrollment_raises(self, db_session, center, user, instance):
        # Create a second center and try to bill with enrollment from it
        _, key_hash = generate_api_key()
        other = TreatmentCenter(
            name="Other Center",
            license_number="LIC-999",
            street_address="2 Oak Ave",
            city="Boulder",
            state="CO",
            zip_code="80301",
            contact_email="other@example.com",
            api_key_hash=key_hash,
            subscription_tier="starter",
        )
        db_session.add(other)
        db_session.flush()

        enrollment = ClientEnrollment(
            treatment_center_id=other.id,
            user_id=user.id,
            client_reference_hash="e" * 64,
            program_type="outpatient",
            is_active=True,
        )
        db_session.add(enrollment)
        db_session.flush()

        stamp = _make_stamp(db_session, user, instance)
        with pytest.raises(ValueError, match="not found"):
            # Billing for center.id but enrollment belongs to other.id
            create_billing_record(
                db_session,
                treatment_center_id=center.id,
                enrollment_id=enrollment.id,
                stamp_id=stamp.id,
                cpt_code="H0015",
            )


# ---------------------------------------------------------------------------
# Chain integrity
# ---------------------------------------------------------------------------

class TestChainIntegrity:
    def _make_records(self, db_session, center, enrollment, user, instance, n=3):
        records = []
        for i in range(n):
            stamp = _make_stamp(db_session, user, instance, minutes=90 + i)
            stamp.user_commitment = chr(ord("a") + i) * 64
            db_session.flush()
            r = create_billing_record(
                db_session,
                treatment_center_id=center.id,
                enrollment_id=enrollment.id,
                stamp_id=stamp.id,
                cpt_code="H0015",
            )
            db_session.flush()
            records.append(r)
        return records

    def test_clean_chain_is_valid(self, db_session, center, enrollment, user, instance):
        self._make_records(db_session, center, enrollment, user, instance, n=5)
        result = verify_chain_integrity(db_session, center.id)
        assert result["valid"] is True
        assert result["records_checked"] == 5

    def test_empty_chain_is_valid(self, db_session, center):
        result = verify_chain_integrity(db_session, center.id)
        assert result["valid"] is True
        assert result["records_checked"] == 0

    def test_tampered_hash_detected(self, db_session, center, enrollment, user, instance):
        records = self._make_records(db_session, center, enrollment, user, instance, n=3)
        # Corrupt the middle record's hash
        records[1].record_hash = "f" * 64
        db_session.flush()
        result = verify_chain_integrity(db_session, center.id)
        assert result["valid"] is False
        assert "broken_at_sequence" in result or "error" in result

    def test_tampered_prev_hash_detected(self, db_session, center, enrollment, user, instance):
        records = self._make_records(db_session, center, enrollment, user, instance, n=3)
        records[2].prev_record_hash = "0" * 64
        db_session.flush()
        result = verify_chain_integrity(db_session, center.id)
        assert result["valid"] is False


# ---------------------------------------------------------------------------
# Billing summary
# ---------------------------------------------------------------------------

class TestBillingSummary:
    def test_summary_aggregates_correctly(self, db_session, center, enrollment, user, instance):
        for i in range(4):
            stamp = _make_stamp(db_session, user, instance, minutes=90 + i)
            stamp.user_commitment = chr(ord("a") + i) * 64
            db_session.flush()
            r = create_billing_record(
                db_session,
                treatment_center_id=center.id,
                enrollment_id=enrollment.id,
                stamp_id=stamp.id,
                cpt_code="H0015",
                amount_billed=250.00,
            )
            db_session.flush()

        period_start = datetime.now(timezone.utc) - timedelta(days=1)
        period_end = datetime.now(timezone.utc) + timedelta(days=1)
        summary = generate_billing_summary(db_session, center.id, period_start, period_end)

        assert summary["total_records"] == 4
        assert summary["total_billed_usd"] == 1000.00
        assert "H0015" in summary["by_cpt_code"]
        assert summary["by_cpt_code"]["H0015"]["count"] == 4

    def test_summary_excludes_out_of_range(self, db_session, center, enrollment, user, instance):
        stamp = _make_stamp(db_session, user, instance)
        create_billing_record(
            db_session,
            treatment_center_id=center.id,
            enrollment_id=enrollment.id,
            stamp_id=stamp.id,
            cpt_code="H0015",
        )
        db_session.flush()

        # Query for a future period — should find nothing
        future_start = datetime.now(timezone.utc) + timedelta(days=10)
        future_end = datetime.now(timezone.utc) + timedelta(days=20)
        summary = generate_billing_summary(db_session, center.id, future_start, future_end)
        assert summary["total_records"] == 0
