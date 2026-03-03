"""
Integration tests for /api/v1/meetings endpoints.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from tests.conftest import make_meeting, make_meeting_instance


class TestListMeetings:
    def test_list_meetings_empty(self, client):
        resp = client.get("/api/v1/meetings/")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_meetings_returns_public_active(self, client, db_session):
        make_meeting(db_session, name="Public Meeting")
        db_session.commit()
        resp = client.get("/api/v1/meetings/")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "Public Meeting"

    def test_list_meetings_excludes_private(self, client, db_session):
        make_meeting(db_session, name="Private", is_public=False)
        db_session.commit()
        resp = client.get("/api/v1/meetings/")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_meetings_excludes_inactive(self, client, db_session):
        make_meeting(db_session, name="Inactive", is_active=False)
        db_session.commit()
        resp = client.get("/api/v1/meetings/")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_meetings_filter_by_type(self, client, db_session):
        make_meeting(db_session, name="AA Meeting", meeting_type="AA")
        make_meeting(db_session, name="NA Meeting", meeting_type="NA")
        db_session.commit()
        resp = client.get("/api/v1/meetings/?meeting_type=AA")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "AA Meeting"

    def test_list_meetings_pagination(self, client, db_session):
        for i in range(5):
            make_meeting(db_session, name=f"Meeting {i}")
        db_session.commit()
        resp = client.get("/api/v1/meetings/?limit=2&skip=0")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_list_meetings_skip(self, client, db_session):
        for i in range(3):
            make_meeting(db_session, name=f"Meeting {i}")
        db_session.commit()
        resp = client.get("/api/v1/meetings/?skip=2")
        assert resp.status_code == 200
        assert len(resp.json()) == 1

    def test_list_meetings_response_schema(self, client, db_session):
        make_meeting(db_session)
        db_session.commit()
        resp = client.get("/api/v1/meetings/")
        item = resp.json()[0]
        required_fields = {"id", "name", "is_virtual", "is_active"}
        assert required_fields.issubset(set(item.keys()))

    def test_list_meetings_invalid_limit_rejected(self, client):
        resp = client.get("/api/v1/meetings/?limit=0")
        assert resp.status_code == 422

    def test_list_meetings_negative_skip_rejected(self, client):
        resp = client.get("/api/v1/meetings/?skip=-1")
        assert resp.status_code == 422


class TestGetMeeting:
    def test_get_existing_meeting(self, client, db_session):
        meeting = make_meeting(db_session, name="Detailed Meeting")
        db_session.commit()
        resp = client.get(f"/api/v1/meetings/{meeting.id}")
        assert resp.status_code == 200
        assert resp.json()["name"] == "Detailed Meeting"

    def test_get_nonexistent_meeting_returns_404(self, client):
        resp = client.get(f"/api/v1/meetings/{uuid.uuid4()}")
        assert resp.status_code == 404

    def test_get_private_meeting_returns_404(self, client, db_session):
        meeting = make_meeting(db_session, is_public=False)
        db_session.commit()
        resp = client.get(f"/api/v1/meetings/{meeting.id}")
        assert resp.status_code == 404

    def test_get_inactive_meeting_returns_404(self, client, db_session):
        meeting = make_meeting(db_session, is_active=False)
        db_session.commit()
        resp = client.get(f"/api/v1/meetings/{meeting.id}")
        assert resp.status_code == 404

    def test_get_meeting_includes_location(self, client, db_session):
        meeting = make_meeting(db_session, latitude=37.7749, longitude=-122.4194, geohash="9q8yy")
        db_session.commit()
        data = client.get(f"/api/v1/meetings/{meeting.id}").json()
        assert data["latitude"] == pytest.approx(37.7749)
        assert data["longitude"] == pytest.approx(-122.4194)
        assert data["geohash"] == "9q8yy"


class TestGetMeetingInstances:
    def test_get_instances_for_meeting(self, client, db_session):
        meeting = make_meeting(db_session)
        inst = make_meeting_instance(db_session, meeting)
        db_session.commit()
        resp = client.get(f"/api/v1/meetings/{meeting.id}/instances")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["id"] == str(inst.id)

    def test_get_instances_excludes_cancelled(self, client, db_session):
        meeting = make_meeting(db_session)
        make_meeting_instance(db_session, meeting, is_cancelled=True)
        db_session.commit()
        resp = client.get(f"/api/v1/meetings/{meeting.id}/instances")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_get_instances_for_nonexistent_meeting(self, client):
        resp = client.get(f"/api/v1/meetings/{uuid.uuid4()}/instances")
        assert resp.status_code == 404

    def test_get_instances_response_schema(self, client, db_session):
        meeting = make_meeting(db_session)
        make_meeting_instance(db_session, meeting)
        db_session.commit()
        resp = client.get(f"/api/v1/meetings/{meeting.id}/instances")
        item = resp.json()[0]
        required = {"id", "meeting_id", "start_time", "end_time", "is_cancelled"}
        assert required.issubset(set(item.keys()))


class TestNearbyMeetings:
    def test_nearby_meetings_no_matches(self, client, db_session):
        # No meetings added - should return empty list
        resp = client.get(
            "/api/v1/meetings/nearby",
            params={"latitude": 37.7749, "longitude": -122.4194},
        )
        assert resp.status_code == 200
        assert resp.json() == []

    def test_nearby_meetings_wrong_type_rejected(self, client):
        resp = client.get(
            "/api/v1/meetings/nearby",
            params={"latitude": "not_a_number", "longitude": -122.4194},
        )
        assert resp.status_code == 422


class TestCheckIn:
    def test_check_in_existing_meeting(self, client, db_session):
        meeting = make_meeting(db_session)
        # Create an active meeting instance so we get the existing-instance branch
        make_meeting_instance(db_session, meeting)
        db_session.commit()
        resp = client.post(
            f"/api/v1/meetings/{meeting.id}/check-in",
            params={"latitude": 37.7749, "longitude": -122.4194},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "instance_id" in data
        assert data["meeting_name"] == meeting.name

    def test_check_in_creates_instance_when_none_active(self, client, db_session):
        meeting = make_meeting(db_session)
        db_session.commit()
        resp = client.post(
            f"/api/v1/meetings/{meeting.id}/check-in",
            params={"latitude": 37.7749, "longitude": -122.4194},
        )
        assert resp.status_code == 200
        assert "instance_id" in resp.json()

    def test_check_in_nonexistent_meeting_returns_404(self, client):
        resp = client.post(
            f"/api/v1/meetings/{uuid.uuid4()}/check-in",
            params={"latitude": 37.7749, "longitude": -122.4194},
        )
        assert resp.status_code == 404
