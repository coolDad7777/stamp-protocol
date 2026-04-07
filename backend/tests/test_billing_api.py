"""
Integration tests for /api/v1/billing/* endpoints.

Full happy-path walkthrough:
  register center → enroll client → create billing record →
  anchor batch → get proof → verify proof

Plus error cases and chain integrity checks.
"""
import secrets
from datetime import datetime, timezone, timedelta
from datetime import time, date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import treatment_centers, billing
from app.db.base import get_db
from app.models.billing import TreatmentCenter, ClientEnrollment

_test_app = FastAPI()
_test_app.include_router(treatment_centers.router, prefix="/api/v1/treatment-centers")
_test_app.include_router(billing.router, prefix="/api/v1/billing")
from app.models.meeting import MeetingInstance, MeetingLocation, MeetingSchedule
from app.models.stamp import Stamp
from app.models.user import User
from app.services.billing_service import generate_api_key


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def client(db_session):
    _test_app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(_test_app) as c:
        yield c
    _test_app.dependency_overrides.clear()


def auth(api_key: str) -> dict:
    return {"Authorization": f"Bearer {api_key}"}


@pytest.fixture
def center_key(db_session):
    """Persist a TreatmentCenter and return (center_obj, raw_api_key)."""
    raw, hashed = generate_api_key()
    c = TreatmentCenter(
        name="Valley Hope",
        license_number="LIC-API-001",
        street_address="5 Hope St",
        city="Tucson",
        state="AZ",
        zip_code="85701",
        contact_email="billing@valleyhope.example",
        api_key_hash=hashed,
        subscription_tier="professional",
    )
    db_session.add(c)
    db_session.flush()
    return c, raw


@pytest.fixture
def user(db_session):
    u = User(
        anonymous_id="C" * 32,
        device_public_key=b"\x02" * 32,
        device_fingerprint="fp" + "2" * 62,
        jurisdiction_id="AZ",
    )
    db_session.add(u)
    db_session.flush()
    return u


@pytest.fixture
def enrollment(db_session, center_key, user):
    center, _ = center_key
    e = ClientEnrollment(
        treatment_center_id=center.id,
        user_id=user.id,
        client_reference_hash="e" * 64,
        program_type="IOP",
        is_active=True,
    )
    db_session.add(e)
    db_session.flush()
    return e


@pytest.fixture
def instance(db_session):
    loc = MeetingLocation(
        facility_name="Valley IOP",
        street_address="5 Hope St",
        city="Tucson",
        state="AZ",
        zip_code="85701",
        primary_geohash="9tbk1xd",
        acceptable_geohashes=["9tbk1xd"],
        verified_by="admin",
        verification_method="gps",
    )
    db_session.add(loc)
    db_session.flush()

    sched = MeetingSchedule(
        location_id=loc.id,
        meeting_name="Afternoon IOP",
        meeting_type="IOP",
        day_of_week=2,
        start_time=time(14, 0),
        duration_minutes=90,
        effective_start_date=date(2026, 1, 1),
        county_jurisdiction="Pima",
        approved_by="admin",
    )
    db_session.add(sched)
    db_session.flush()

    now = datetime.now(timezone.utc)
    inst = MeetingInstance(
        schedule_id=sched.id,
        meeting_date=now.date(),
        start_time=now,
        end_time=now + timedelta(hours=2),
        session_token=secrets.token_hex(16),
        meeting_salt=secrets.token_hex(16),
    )
    db_session.add(inst)
    db_session.flush()
    return inst


def _make_verified_stamp(db_session, user, instance, *, minutes=90, commitment_char="a"):
    now = datetime.now(timezone.utc)
    s = Stamp(
        user_id=user.id,
        instance_id=instance.id,
        check_in_geohash="9tbk1xd",
        check_in_timestamp=now - timedelta(minutes=minutes),
        check_out_geohash="9tbk1xd",
        check_out_timestamp=now,
        actual_duration_minutes=minutes,
        required_duration_minutes=90,
        is_duration_valid=True,
        check_in_signature="sig_in",
        check_out_signature="sig_out",
        user_commitment=commitment_char * 64,
        server_challenge_nonce="b" * 64,
        challenge_response="c" * 64,
        validation_status="verified",
    )
    db_session.add(s)
    db_session.flush()
    return s


# ---------------------------------------------------------------------------
# CPT code listing
# ---------------------------------------------------------------------------

class TestCptCodes:
    def test_returns_list(self, client):
        resp = client.get("/api/v1/billing/cpt-codes")
        assert resp.status_code == 200
        codes = resp.json()
        assert isinstance(codes, list)
        assert len(codes) > 0

    def test_h0015_present(self, client):
        resp = client.get("/api/v1/billing/cpt-codes")
        codes_dict = {item["code"]: item["description"] for item in resp.json()}
        assert "H0015" in codes_dict
        assert "IOP" in codes_dict["H0015"]

    def test_no_auth_required(self, client):
        """CPT code list is public."""
        resp = client.get("/api/v1/billing/cpt-codes")
        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# Create billing record
# ---------------------------------------------------------------------------

class TestCreateRecord:
    def test_full_create_flow(self, client, db_session, center_key, enrollment, user, instance):
        _, key = center_key
        stamp = _make_verified_stamp(db_session, user, instance)

        resp = client.post(
            "/api/v1/billing/records",
            json={
                "enrollment_id": str(enrollment.id),
                "stamp_id": str(stamp.id),
                "cpt_code": "H0015",
                "units_billed": 1,
                "amount_billed": 250.00,
                "payer_id": "BCBS",
            },
            headers=auth(key),
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["cpt_code"] == "H0015"
        assert body["billing_status"] == "pending"
        assert body["chain_sequence"] == 0
        assert body["anchor_id"] is None

    def test_invalid_cpt_returns_422(self, client, db_session, center_key, enrollment, user, instance):
        _, key = center_key
        stamp = _make_verified_stamp(db_session, user, instance)
        resp = client.post(
            "/api/v1/billing/records",
            json={
                "enrollment_id": str(enrollment.id),
                "stamp_id": str(stamp.id),
                "cpt_code": "FAKE99",
            },
            headers=auth(key),
        )
        assert resp.status_code == 422

    def test_pending_stamp_returns_422(self, client, db_session, center_key, enrollment, user, instance):
        _, key = center_key
        stamp = _make_verified_stamp(db_session, user, instance)
        stamp.validation_status = "pending"
        db_session.flush()
        resp = client.post(
            "/api/v1/billing/records",
            json={
                "enrollment_id": str(enrollment.id),
                "stamp_id": str(stamp.id),
                "cpt_code": "H0015",
            },
            headers=auth(key),
        )
        assert resp.status_code == 422

    def test_no_auth_returns_422(self, client, db_session, enrollment, user, instance):
        stamp = _make_verified_stamp(db_session, user, instance)
        resp = client.post(
            "/api/v1/billing/records",
            json={
                "enrollment_id": str(enrollment.id),
                "stamp_id": str(stamp.id),
                "cpt_code": "H0015",
            },
        )
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# List and get records
# ---------------------------------------------------------------------------

class TestListRecords:
    def test_list_returns_own_records_only(self, client, db_session, center_key, enrollment, user, instance):
        _, key = center_key
        for i in range(3):
            stamp = _make_verified_stamp(db_session, user, instance, minutes=90 + i, commitment_char=chr(ord("a") + i))
            client.post(
                "/api/v1/billing/records",
                json={"enrollment_id": str(enrollment.id), "stamp_id": str(stamp.id), "cpt_code": "H0015"},
                headers=auth(key),
            )

        resp = client.get("/api/v1/billing/records", headers=auth(key))
        assert resp.status_code == 200
        assert len(resp.json()) == 3

    def test_filter_by_status(self, client, db_session, center_key, enrollment, user, instance):
        _, key = center_key
        stamp = _make_verified_stamp(db_session, user, instance)
        client.post(
            "/api/v1/billing/records",
            json={"enrollment_id": str(enrollment.id), "stamp_id": str(stamp.id), "cpt_code": "90853"},
            headers=auth(key),
        )

        resp = client.get("/api/v1/billing/records?billing_status=pending", headers=auth(key))
        assert resp.status_code == 200
        assert len(resp.json()) >= 1

        resp2 = client.get("/api/v1/billing/records?billing_status=paid", headers=auth(key))
        assert len(resp2.json()) == 0

    def test_get_single_record(self, client, db_session, center_key, enrollment, user, instance):
        _, key = center_key
        stamp = _make_verified_stamp(db_session, user, instance)
        create_resp = client.post(
            "/api/v1/billing/records",
            json={"enrollment_id": str(enrollment.id), "stamp_id": str(stamp.id), "cpt_code": "H0015"},
            headers=auth(key),
        )
        record_id = create_resp.json()["id"]
        resp = client.get(f"/api/v1/billing/records/{record_id}", headers=auth(key))
        assert resp.status_code == 200
        assert resp.json()["id"] == record_id

    def test_get_missing_record_returns_404(self, client, center_key):
        _, key = center_key
        import uuid
        resp = client.get(f"/api/v1/billing/records/{uuid.uuid4()}", headers=auth(key))
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Status update
# ---------------------------------------------------------------------------

class TestUpdateStatus:
    def test_mark_submitted(self, client, db_session, center_key, enrollment, user, instance):
        _, key = center_key
        stamp = _make_verified_stamp(db_session, user, instance)
        create_resp = client.post(
            "/api/v1/billing/records",
            json={"enrollment_id": str(enrollment.id), "stamp_id": str(stamp.id), "cpt_code": "H0015"},
            headers=auth(key),
        )
        record_id = create_resp.json()["id"]

        resp = client.patch(
            f"/api/v1/billing/records/{record_id}/status",
            json={"billing_status": "submitted", "claim_reference": "CLM-123"},
            headers=auth(key),
        )
        assert resp.status_code == 200
        assert resp.json()["billing_status"] == "submitted"

    def test_mark_paid_with_amount(self, client, db_session, center_key, enrollment, user, instance):
        _, key = center_key
        stamp = _make_verified_stamp(db_session, user, instance)
        create_resp = client.post(
            "/api/v1/billing/records",
            json={"enrollment_id": str(enrollment.id), "stamp_id": str(stamp.id), "cpt_code": "H0015", "amount_billed": 300.0},
            headers=auth(key),
        )
        record_id = create_resp.json()["id"]
        resp = client.patch(
            f"/api/v1/billing/records/{record_id}/status",
            json={"billing_status": "paid", "amount_paid": 280.0},
            headers=auth(key),
        )
        assert resp.status_code == 200
        assert resp.json()["billing_status"] == "paid"


# ---------------------------------------------------------------------------
# Blockchain anchoring (local mode — no RPC URL)
# ---------------------------------------------------------------------------

class TestAnchor:
    def _create_record(self, client, db_session, key, enrollment, user, instance, char="a"):
        stamp = _make_verified_stamp(db_session, user, instance, commitment_char=char)
        resp = client.post(
            "/api/v1/billing/records",
            json={"enrollment_id": str(enrollment.id), "stamp_id": str(stamp.id), "cpt_code": "H0015"},
            headers=auth(key),
        )
        assert resp.status_code == 201
        return resp.json()

    def test_anchor_returns_201(self, client, db_session, center_key, enrollment, user, instance):
        _, key = center_key
        self._create_record(client, db_session, key, enrollment, user, instance)
        resp = client.post("/api/v1/billing/anchor", json={"network": "local"}, headers=auth(key))
        assert resp.status_code == 201
        body = resp.json()
        assert body["merkle_root"].startswith("0x")
        assert body["network"] == "local"
        assert body["records_count"] == 1

    def test_anchor_links_records(self, client, db_session, center_key, enrollment, user, instance):
        _, key = center_key
        for ch in "abc":
            self._create_record(client, db_session, key, enrollment, user, instance, char=ch)

        anchor_resp = client.post("/api/v1/billing/anchor", json={"network": "local"}, headers=auth(key))
        assert anchor_resp.status_code == 201
        anchor_id = anchor_resp.json()["id"]
        assert anchor_resp.json()["records_count"] == 3

        # All records should now show anchor_id
        records = client.get("/api/v1/billing/records", headers=auth(key)).json()
        for r in records:
            assert r["anchor_id"] == anchor_id

    def test_anchor_with_no_records_returns_422(self, client, center_key):
        _, key = center_key
        resp = client.post("/api/v1/billing/anchor", json={"network": "local"}, headers=auth(key))
        assert resp.status_code == 422

    def test_second_anchor_only_captures_new_records(self, client, db_session, center_key, enrollment, user, instance):
        _, key = center_key
        self._create_record(client, db_session, key, enrollment, user, instance, char="x")
        client.post("/api/v1/billing/anchor", json={"network": "local"}, headers=auth(key))

        # Add one more record
        self._create_record(client, db_session, key, enrollment, user, instance, char="y")
        resp2 = client.post("/api/v1/billing/anchor", json={"network": "local"}, headers=auth(key))
        assert resp2.status_code == 201
        assert resp2.json()["records_count"] == 1

    def test_list_anchors(self, client, db_session, center_key, enrollment, user, instance):
        _, key = center_key
        self._create_record(client, db_session, key, enrollment, user, instance)
        client.post("/api/v1/billing/anchor", json={"network": "local"}, headers=auth(key))
        resp = client.get("/api/v1/billing/anchors", headers=auth(key))
        assert resp.status_code == 200
        assert len(resp.json()) == 1


# ---------------------------------------------------------------------------
# Merkle proof
# ---------------------------------------------------------------------------

class TestMerkleProof:
    def _full_setup(self, client, db_session, center_key, enrollment, user, instance, n=4):
        _, key = center_key
        records = []
        for i in range(n):
            stamp = _make_verified_stamp(db_session, user, instance, minutes=90 + i, commitment_char=chr(ord("a") + i))
            resp = client.post(
                "/api/v1/billing/records",
                json={"enrollment_id": str(enrollment.id), "stamp_id": str(stamp.id), "cpt_code": "H0015"},
                headers=auth(key),
            )
            records.append(resp.json())
        client.post("/api/v1/billing/anchor", json={"network": "local"}, headers=auth(key))
        return key, records

    def test_get_proof_returns_steps(self, client, db_session, center_key, enrollment, user, instance):
        key, records = self._full_setup(client, db_session, center_key, enrollment, user, instance)
        record_id = records[0]["id"]
        resp = client.get(f"/api/v1/billing/records/{record_id}/proof", headers=auth(key))
        assert resp.status_code == 200
        body = resp.json()
        assert "proof_steps" in body
        assert len(body["proof_steps"]) > 0
        assert body["merkle_root"].startswith("0x")

    def test_proof_before_anchor_returns_422(self, client, db_session, center_key, enrollment, user, instance):
        _, key = center_key
        stamp = _make_verified_stamp(db_session, user, instance)
        resp = client.post(
            "/api/v1/billing/records",
            json={"enrollment_id": str(enrollment.id), "stamp_id": str(stamp.id), "cpt_code": "H0015"},
            headers=auth(key),
        )
        record_id = resp.json()["id"]
        proof_resp = client.get(f"/api/v1/billing/records/{record_id}/proof", headers=auth(key))
        assert proof_resp.status_code == 422

    def test_verify_proof_returns_true(self, client, db_session, center_key, enrollment, user, instance):
        key, records = self._full_setup(client, db_session, center_key, enrollment, user, instance)
        record_id = records[1]["id"]
        proof_resp = client.get(f"/api/v1/billing/records/{record_id}/proof", headers=auth(key))
        body = proof_resp.json()

        verify_resp = client.post(
            "/api/v1/billing/verify-proof",
            json={
                "merkle_root": body["merkle_root"],
                "record_hash": body["record_hash"],
                "proof_steps": body["proof_steps"],
            },
        )
        assert verify_resp.status_code == 200
        assert verify_resp.json()["valid"] is True

    def test_verify_proof_with_tampered_hash_returns_false(self, client, db_session, center_key, enrollment, user, instance):
        key, records = self._full_setup(client, db_session, center_key, enrollment, user, instance)
        record_id = records[0]["id"]
        proof_resp = client.get(f"/api/v1/billing/records/{record_id}/proof", headers=auth(key))
        body = proof_resp.json()

        verify_resp = client.post(
            "/api/v1/billing/verify-proof",
            json={
                "merkle_root": body["merkle_root"],
                "record_hash": "f" * 64,   # tampered
                "proof_steps": body["proof_steps"],
            },
        )
        assert verify_resp.json()["valid"] is False

    def test_verify_proof_is_public_no_auth_needed(self, client, db_session, center_key, enrollment, user, instance):
        key, records = self._full_setup(client, db_session, center_key, enrollment, user, instance)
        record_id = records[0]["id"]
        proof_resp = client.get(f"/api/v1/billing/records/{record_id}/proof", headers=auth(key))
        body = proof_resp.json()

        # Call verify-proof WITHOUT auth headers
        verify_resp = client.post(
            "/api/v1/billing/verify-proof",
            json={
                "merkle_root": body["merkle_root"],
                "record_hash": body["record_hash"],
                "proof_steps": body["proof_steps"],
            },
        )
        assert verify_resp.status_code == 200
        assert verify_resp.json()["valid"] is True


# ---------------------------------------------------------------------------
# Billing reports
# ---------------------------------------------------------------------------

class TestBillingReports:
    def test_summary_report(self, client, db_session, center_key, enrollment, user, instance):
        _, key = center_key
        for i in range(3):
            stamp = _make_verified_stamp(db_session, user, instance, minutes=90 + i, commitment_char=chr(ord("a") + i))
            client.post(
                "/api/v1/billing/records",
                json={
                    "enrollment_id": str(enrollment.id),
                    "stamp_id": str(stamp.id),
                    "cpt_code": "H0015",
                    "amount_billed": 200.0,
                },
                headers=auth(key),
            )

        now = datetime.now(timezone.utc)
        resp = client.get(
            "/api/v1/billing/reports/summary",
            params={
                "period_start": (now - timedelta(days=1)).isoformat(),
                "period_end": (now + timedelta(days=1)).isoformat(),
            },
            headers=auth(key),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["total_records"] == 3
        assert body["total_billed_usd"] == 600.0

    def test_invalid_period_returns_422(self, client, center_key):
        _, key = center_key
        now = datetime.now(timezone.utc)
        resp = client.get(
            "/api/v1/billing/reports/summary",
            params={
                "period_start": (now + timedelta(days=1)).isoformat(),
                "period_end": now.isoformat(),
            },
            headers=auth(key),
        )
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Chain integrity endpoint
# ---------------------------------------------------------------------------

class TestChainVerifyEndpoint:
    def test_clean_chain_returns_valid(self, client, db_session, center_key, enrollment, user, instance):
        _, key = center_key
        for i in range(3):
            stamp = _make_verified_stamp(db_session, user, instance, minutes=90 + i, commitment_char=chr(ord("a") + i))
            client.post(
                "/api/v1/billing/records",
                json={"enrollment_id": str(enrollment.id), "stamp_id": str(stamp.id), "cpt_code": "H0015"},
                headers=auth(key),
            )

        resp = client.get("/api/v1/billing/chain/verify", headers=auth(key))
        assert resp.status_code == 200
        assert resp.json()["valid"] is True
        assert resp.json()["records_checked"] == 3

    def test_empty_chain_is_valid(self, client, center_key):
        _, key = center_key
        resp = client.get("/api/v1/billing/chain/verify", headers=auth(key))
        assert resp.status_code == 200
        assert resp.json()["valid"] is True
