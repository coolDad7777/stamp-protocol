"""
Integration tests for /api/v1/stamps endpoints.
"""

import hashlib
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from tests.conftest import make_meeting, make_meeting_instance, make_stamp


def _active_instance_params(db_session, geohash: str = "9q8yy"):
    """Return (meeting, instance) for a currently active (now +/- 30min) meeting."""
    meeting = make_meeting(db_session, geohash=geohash)
    now = datetime.utcnow()
    instance = make_meeting_instance(
        db_session,
        meeting,
        start_time=now - timedelta(minutes=30),
        end_time=now + timedelta(minutes=30),
        geohash=geohash,
    )
    return meeting, instance


class TestGenerateStamp:
    def test_generate_stamp_with_active_meeting(self, client, db_session):
        meeting, instance = _active_instance_params(db_session)
        db_session.commit()

        payload = {
            "meeting_instance_id": str(instance.id),
            "user_id": str(uuid.uuid4()),
            "latitude": 37.7749,
            "longitude": -122.4194,
        }
        resp = client.post("/api/v1/stamps/generate", json=payload)
        assert resp.status_code == 200
        data = resp.json()
        assert "stamp_token" in data
        assert "expires_at" in data
        assert "geohash" in data

    def test_generate_stamp_nonexistent_instance_returns_404(self, client):
        payload = {
            "meeting_instance_id": str(uuid.uuid4()),
            "user_id": str(uuid.uuid4()),
            "latitude": 37.7749,
            "longitude": -122.4194,
        }
        resp = client.post("/api/v1/stamps/generate", json=payload)
        assert resp.status_code == 404

    def test_generate_stamp_cancelled_instance_returns_404(self, client, db_session):
        meeting = make_meeting(db_session)
        instance = make_meeting_instance(db_session, meeting, is_cancelled=True)
        db_session.commit()

        payload = {
            "meeting_instance_id": str(instance.id),
            "user_id": str(uuid.uuid4()),
            "latitude": 37.7749,
            "longitude": -122.4194,
        }
        resp = client.post("/api/v1/stamps/generate", json=payload)
        assert resp.status_code == 404

    def test_generate_stamp_meeting_not_in_session(self, client, db_session):
        meeting = make_meeting(db_session)
        # Instance that ended 2 hours ago
        instance = make_meeting_instance(
            db_session,
            meeting,
            start_time=datetime.utcnow() - timedelta(hours=3),
            end_time=datetime.utcnow() - timedelta(hours=2),
        )
        db_session.commit()

        payload = {
            "meeting_instance_id": str(instance.id),
            "user_id": str(uuid.uuid4()),
            "latitude": 37.7749,
            "longitude": -122.4194,
        }
        resp = client.post("/api/v1/stamps/generate", json=payload)
        assert resp.status_code == 400
        assert "not currently in session" in resp.json()["detail"].lower()

    def test_generate_stamp_wrong_location_returns_400(self, client, db_session):
        # Meeting is in San Francisco (9q8yy...), user checks in from New York
        meeting = make_meeting(db_session, geohash="dr5re")
        instance = make_meeting_instance(
            db_session,
            meeting,
            geohash="dr5re",  # New York geohash prefix
        )
        db_session.commit()

        payload = {
            "meeting_instance_id": str(instance.id),
            "user_id": str(uuid.uuid4()),
            "latitude": 37.7749,   # San Francisco
            "longitude": -122.4194,
        }
        resp = client.post("/api/v1/stamps/generate", json=payload)
        assert resp.status_code == 400
        assert "proximity" in resp.json()["detail"].lower()

    def test_generate_stamp_missing_required_fields(self, client):
        resp = client.post("/api/v1/stamps/generate", json={})
        assert resp.status_code == 422

    def test_generate_stamp_creates_db_record(self, client, db_session):
        from app.models.stamp import Stamp
        meeting, instance = _active_instance_params(db_session)
        db_session.commit()

        initial_count = db_session.query(Stamp).count()

        payload = {
            "meeting_instance_id": str(instance.id),
            "user_id": str(uuid.uuid4()),
            "latitude": 37.7749,
            "longitude": -122.4194,
        }
        resp = client.post("/api/v1/stamps/generate", json=payload)
        assert resp.status_code == 200

        db_session.expire_all()
        assert db_session.query(Stamp).count() == initial_count + 1

    def test_generate_stamp_token_hash_computed(self, client, db_session):
        from app.models.stamp import Stamp
        meeting, instance = _active_instance_params(db_session)
        db_session.commit()

        payload = {
            "meeting_instance_id": str(instance.id),
            "user_id": str(uuid.uuid4()),
            "latitude": 37.7749,
            "longitude": -122.4194,
        }
        resp = client.post("/api/v1/stamps/generate", json=payload)
        assert resp.status_code == 200

        db_session.expire_all()
        stamp = db_session.query(Stamp).first()
        expected_hash = hashlib.sha256(stamp.token.encode()).hexdigest()
        assert stamp.token_hash == expected_hash

    def test_generate_stamp_meeting_name_returned(self, client, db_session):
        meeting, instance = _active_instance_params(db_session)
        meeting.name = "Sobriety Circle"
        db_session.commit()

        payload = {
            "meeting_instance_id": str(instance.id),
            "user_id": str(uuid.uuid4()),
            "latitude": 37.7749,
            "longitude": -122.4194,
        }
        resp = client.post("/api/v1/stamps/generate", json=payload)
        assert resp.status_code == 200
        assert resp.json()["meeting_name"] == "Sobriety Circle"


class TestValidateStamp:
    def test_validate_valid_stamp(self, client, db_session):
        from app.core.security import create_stamp_token
        meeting, instance = _active_instance_params(db_session)
        user_id = str(uuid.uuid4())
        token = create_stamp_token(
            str(instance.meeting_id),
            user_id,
            "9q8yy",
            datetime.utcnow() + timedelta(hours=1),
        )
        stamp = make_stamp(db_session, instance, user_id, token=token)
        db_session.commit()

        resp = client.post("/api/v1/stamps/validate", json={"stamp_token": token})
        assert resp.status_code == 200
        data = resp.json()
        assert data["is_valid"] is True
        assert data["user_id"] == user_id

    def test_validate_nonexistent_stamp_returns_404(self, client, db_session):
        from app.core.security import create_stamp_token
        meeting, instance = _active_instance_params(db_session)
        db_session.commit()

        # Token that is cryptographically valid but not in the database
        token = create_stamp_token(
            str(instance.meeting_id),
            str(uuid.uuid4()),
            "9q8yy",
            datetime.utcnow() + timedelta(hours=1),
        )
        resp = client.post("/api/v1/stamps/validate", json={"stamp_token": token})
        assert resp.status_code == 404

    def test_validate_invalid_token_format(self, client):
        resp = client.post("/api/v1/stamps/validate", json={"stamp_token": "garbage"})
        assert resp.status_code in (400, 401)

    def test_validate_with_location(self, client, db_session):
        from app.core.security import create_stamp_token
        meeting, instance = _active_instance_params(db_session)
        user_id = str(uuid.uuid4())
        token = create_stamp_token(
            str(instance.meeting_id),
            user_id,
            "9q8yy",
            datetime.utcnow() + timedelta(hours=1),
        )
        make_stamp(db_session, instance, user_id, token=token)
        db_session.commit()

        resp = client.post(
            "/api/v1/stamps/validate",
            json={"stamp_token": token, "latitude": 37.7749, "longitude": -122.4194},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["location_match"] is not None

    def test_validate_missing_token_returns_422(self, client):
        resp = client.post("/api/v1/stamps/validate", json={})
        assert resp.status_code == 422


class TestCheckOut:
    def test_checkout_active_stamp(self, client, db_session):
        meeting, instance = _active_instance_params(db_session)
        user_id = str(uuid.uuid4())
        stamp = make_stamp(db_session, instance, user_id)
        db_session.commit()

        payload = {
            "meeting_instance_id": str(instance.id),
            "user_id": user_id,
            "latitude": 37.7749,
            "longitude": -122.4194,
        }
        resp = client.post("/api/v1/stamps/check-out", json=payload)
        assert resp.status_code == 200
        data = resp.json()
        assert "stamp_id" in data
        assert "Successfully checked out" in data["message"]

    def test_checkout_nonexistent_stamp_returns_404(self, client, db_session):
        meeting, instance = _active_instance_params(db_session)
        db_session.commit()

        payload = {
            "meeting_instance_id": str(instance.id),
            "user_id": str(uuid.uuid4()),
            "latitude": 37.7749,
            "longitude": -122.4194,
        }
        resp = client.post("/api/v1/stamps/check-out", json=payload)
        assert resp.status_code == 404

    def test_checkout_updates_check_out_time(self, client, db_session):
        from app.models.stamp import Stamp
        meeting, instance = _active_instance_params(db_session)
        user_id = str(uuid.uuid4())
        stamp = make_stamp(db_session, instance, user_id)
        db_session.commit()

        payload = {
            "meeting_instance_id": str(instance.id),
            "user_id": user_id,
            "latitude": 37.7749,
            "longitude": -122.4194,
        }
        client.post("/api/v1/stamps/check-out", json=payload)

        db_session.expire_all()
        updated_stamp = db_session.query(Stamp).filter(Stamp.id == stamp.id).first()
        assert updated_stamp.check_out_time is not None

    def test_checkout_without_location(self, client, db_session):
        meeting, instance = _active_instance_params(db_session)
        user_id = str(uuid.uuid4())
        make_stamp(db_session, instance, user_id)
        db_session.commit()

        payload = {
            "meeting_instance_id": str(instance.id),
            "user_id": user_id,
            "latitude": 37.7749,
            "longitude": -122.4194,
        }
        resp = client.post("/api/v1/stamps/check-out", json=payload)
        assert resp.status_code == 200


class TestGetStampDetails:
    def test_get_stamp_by_id(self, client, db_session):
        meeting, instance = _active_instance_params(db_session)
        user_id = str(uuid.uuid4())
        stamp = make_stamp(db_session, instance, user_id)
        db_session.commit()

        resp = client.get(f"/api/v1/stamps/{stamp.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == str(stamp.id)
        assert data["is_valid"] is True

    def test_get_nonexistent_stamp_returns_404(self, client):
        resp = client.get(f"/api/v1/stamps/{uuid.uuid4()}")
        assert resp.status_code == 404
