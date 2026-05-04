"""
Client usability and security tests for stamp check-in/out and QR verification.

Covers geohash validation (geofence), SHA-256 commitment hash at check-in,
check-out preimage verification, and JWT binding to stored geohash + commitment.
"""
import hashlib
import secrets
import uuid as uuid_mod
from datetime import datetime, timezone, timedelta, date, time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import stamps, validator as validator_router
from app.db.base import get_db
from app.core.security import create_access_token
from app.models.meeting import MeetingInstance, MeetingLocation, MeetingSchedule
from app.models.stamp import Stamp
from app.models.user import User


_app = FastAPI()
_app.include_router(stamps.router, prefix="/api/v1/stamps", tags=["stamps"])
_app.include_router(validator_router.router, prefix="/api/v1/validator", tags=["validator"])


@pytest.fixture
def client(db_session):
    _app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(_app) as c:
        yield c
    _app.dependency_overrides.clear()


@pytest.fixture
def user(db_session):
    u = User(
        anonymous_id="S" * 32,
        device_public_key=b"\x03" * 32,
        device_fingerprint="fp" + "s" * 62,
        jurisdiction_id="CO",
    )
    db_session.add(u)
    db_session.flush()
    return u


@pytest.fixture
def meeting_instance(db_session):
    loc = MeetingLocation(
        facility_name="Test IOP",
        street_address="1 Test St",
        city="Denver",
        state="CO",
        zip_code="80202",
        primary_geohash="9xjp1xd",
        acceptable_geohashes=["9xjp1xd", "9xjp1xe"],
        verified_by="admin",
        verification_method="gps",
    )
    db_session.add(loc)
    db_session.flush()
    sched = MeetingSchedule(
        location_id=loc.id,
        meeting_name="Group",
        meeting_type="IOP",
        day_of_week=1,
        start_time=time(9, 0),
        duration_minutes=90,
        effective_start_date=date(2026, 1, 1),
        county_jurisdiction="Denver",
        approved_by="admin",
    )
    db_session.add(sched)
    db_session.flush()
    now = datetime.now(timezone.utc)
    inst = MeetingInstance(
        schedule_id=sched.id,
        meeting_date=now.date(),
        start_time=now - timedelta(hours=1),
        end_time=now + timedelta(hours=3),
        session_token=secrets.token_hex(16),
        meeting_salt=secrets.token_hex(16),
        is_cancelled=False,
    )
    db_session.add(inst)
    db_session.flush()
    return inst


def _user_token(user: User) -> str:
    return create_access_token({"user_id": str(user.id)})


def _check_in_payload(instance_id: str, geohash: str, *, commitment_preimage: str = "client-secret-preimage-ok"):
    ts = datetime.now(timezone.utc) - timedelta(minutes=80)
    h = hashlib.sha256(commitment_preimage.encode()).hexdigest()
    return {
        "instance_id": instance_id,
        "geohash": geohash,
        "timestamp": ts.isoformat(),
        "device_location_hash": "d" * 64,
        "commitment_hash": h,
        "nonce": "n" * 32,
        "signature": "check-in-sig",
    }


class TestGeohashClientValidation:
    def test_invalid_geohash_alphabet_returns_422(self, client, user, meeting_instance):
        body = _check_in_payload(str(meeting_instance.id), "aaaaaaa")
        r = client.post(
            "/api/v1/stamps/check-in",
            json=body,
            headers={"Authorization": f"Bearer {_user_token(user)}"},
        )
        assert r.status_code == 422

    def test_geohash_outside_facility_returns_403(self, client, user, meeting_instance):
        body = _check_in_payload(str(meeting_instance.id), "dr5regw")
        r = client.post(
            "/api/v1/stamps/check-in",
            json=body,
            headers={"Authorization": f"Bearer {_user_token(user)}"},
        )
        assert r.status_code == 403
        assert "Location" in r.json().get("detail", "")

    def test_acceptable_neighbor_geohash_check_in_ok(self, client, user, meeting_instance):
        body = _check_in_payload(str(meeting_instance.id), "9xjp1xe")
        r = client.post(
            "/api/v1/stamps/check-in",
            json=body,
            headers={"Authorization": f"Bearer {_user_token(user)}"},
        )
        assert r.status_code == 201, r.text
        data = r.json()
        assert data["check_in_verified"] is True
        assert "9xjp1xd" in data["required_geohashes"] and "9xjp1xe" in data["required_geohashes"]
        assert len(data["server_challenge"]) >= 16


class TestCommitmentAndGeoBinding:
    def test_check_out_wrong_commitment_returns_403(self, client, db_session, user, meeting_instance):
        preimage = "same-secret-throughout"
        body = _check_in_payload(str(meeting_instance.id), "9xjp1xd", commitment_preimage=preimage)
        r = client.post(
            "/api/v1/stamps/check-in",
            json=body,
            headers={"Authorization": f"Bearer {_user_token(user)}"},
        )
        assert r.status_code == 201, r.text
        stamp_id = r.json()["stamp_id"]

        co = client.post(
            "/api/v1/stamps/check-out",
            json={
                "stamp_id": stamp_id,
                "geohash": "9xjp1xd",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "commitment": "wrong-opening-not-the-preimage",
                "challenge_response": "c" * 64,
                "signature": "out-sig",
            },
            headers={"Authorization": f"Bearer {_user_token(user)}"},
        )
        assert co.status_code == 403
        assert "commitment" in co.json().get("detail", "").lower()

    def test_check_out_wrong_geohash_returns_403(self, client, user, meeting_instance):
        preimage = "geo-binding-secret"
        body = _check_in_payload(str(meeting_instance.id), "9xjp1xd", commitment_preimage=preimage)
        r = client.post(
            "/api/v1/stamps/check-in",
            json=body,
            headers={"Authorization": f"Bearer {_user_token(user)}"},
        )
        assert r.status_code == 201, r.text
        stamp_id = r.json()["stamp_id"]

        co = client.post(
            "/api/v1/stamps/check-out",
            json={
                "stamp_id": stamp_id,
                "geohash": "dr5regw",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "commitment": preimage,
                "challenge_response": "c" * 64,
                "signature": "out-sig",
            },
            headers={"Authorization": f"Bearer {_user_token(user)}"},
        )
        assert co.status_code == 403

    def test_full_flow_qr_verify_and_jwt_geo_commitment_binding(self, client, db_session, user, meeting_instance):
        preimage = "full-flow-secret-value"
        body = _check_in_payload(str(meeting_instance.id), "9xjp1xd", commitment_preimage=preimage)
        r = client.post(
            "/api/v1/stamps/check-in",
            json=body,
            headers={"Authorization": f"Bearer {_user_token(user)}"},
        )
        assert r.status_code == 201, r.text
        stamp_id = r.json()["stamp_id"]

        co = client.post(
            "/api/v1/stamps/check-out",
            json={
                "stamp_id": stamp_id,
                "geohash": "9xjp1xd",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "commitment": preimage,
                "challenge_response": "c" * 64,
                "signature": "out-sig",
            },
            headers={"Authorization": f"Bearer {_user_token(user)}"},
        )
        assert co.status_code == 200, co.text
        out = co.json()
        assert out["status"] == "verified"
        assert out["qr_payload"]

        vr = client.post("/api/v1/stamps/verify", json={"qr_payload": out["qr_payload"]})
        assert vr.status_code == 200
        assert vr.json()["valid"] is True
        assert vr.json()["stamp_id"] == stamp_id

        st = db_session.query(Stamp).filter(Stamp.id == uuid_mod.UUID(stamp_id)).first()
        st.user_commitment = "0" * 64
        db_session.flush()

        vr2 = client.post("/api/v1/stamps/verify", json={"qr_payload": out["qr_payload"]})
        assert vr2.json()["valid"] is False
        assert "commitment" in (vr2.json().get("error") or "").lower()

    def test_quick_scan_rejects_commitment_mismatch(self, client, db_session, user, meeting_instance):
        preimage = "quick-scan-test"
        body = _check_in_payload(str(meeting_instance.id), "9xjp1xd", commitment_preimage=preimage)
        r = client.post(
            "/api/v1/stamps/check-in",
            json=body,
            headers={"Authorization": f"Bearer {_user_token(user)}"},
        )
        assert r.status_code == 201, r.text
        stamp_id = r.json()["stamp_id"]
        co = client.post(
            "/api/v1/stamps/check-out",
            json={
                "stamp_id": stamp_id,
                "geohash": "9xjp1xd",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "commitment": preimage,
                "challenge_response": "c" * 64,
                "signature": "out-sig",
            },
            headers={"Authorization": f"Bearer {_user_token(user)}"},
        )
        assert co.status_code == 200, co.text
        qr = co.json()["qr_payload"]

        st = db_session.query(Stamp).filter(Stamp.id == uuid_mod.UUID(stamp_id)).first()
        st.user_commitment = "f" * 64
        db_session.flush()

        scan = client.get(
            "/api/v1/validator/quick-scan",
            params={"qr_payload": qr, "jurisdiction": "CO"},
        )
        assert scan.status_code == 200
        assert scan.json()["valid"] is False
        assert "commitment" in (scan.json().get("error") or "").lower()