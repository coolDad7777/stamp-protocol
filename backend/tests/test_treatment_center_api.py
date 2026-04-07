"""
Integration tests for /api/v1/treatment-centers/* endpoints.
Uses TestClient with a fresh in-memory SQLite DB per test.
"""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

# Build a minimal test app that only mounts the routes we're testing,
# avoiding the pre-existing import issue in validator.py / stamps.py.
from app.api.v1 import treatment_centers, billing
from app.db.base import get_db
from app.services.billing_service import generate_api_key

_test_app = FastAPI()
_test_app.include_router(treatment_centers.router, prefix="/api/v1/treatment-centers")
_test_app.include_router(billing.router, prefix="/api/v1/billing")


# ---------------------------------------------------------------------------
# Client fixture — overrides the DB dependency
# ---------------------------------------------------------------------------

@pytest.fixture
def client(db_session):
    _test_app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(_test_app) as c:
        yield c
    _test_app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

VALID_CENTER = {
    "name": "Sunrise Recovery",
    "license_number": "LIC-TEST-001",
    "npi_number": "1234567890",
    "street_address": "100 Wellness Blvd",
    "city": "Denver",
    "state": "CO",
    "zip_code": "80201",
    "contact_email": "admin@sunrise.example",
    "subscription_tier": "professional",
}


def register_center(client, payload=None):
    """Register a center and return (response_json, api_key)."""
    data = payload or VALID_CENTER
    resp = client.post("/api/v1/treatment-centers/register", json=data)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    return body, body["api_key"]


def auth(api_key: str) -> dict:
    return {"Authorization": f"Bearer {api_key}"}


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------

class TestRegister:
    def test_register_returns_201(self, client):
        resp = client.post("/api/v1/treatment-centers/register", json=VALID_CENTER)
        assert resp.status_code == 201

    def test_response_includes_api_key(self, client):
        body, key = register_center(client)
        assert key.startswith("stmp_")

    def test_response_does_not_expose_key_hash(self, client):
        body, _ = register_center(client)
        assert "api_key_hash" not in body

    def test_duplicate_license_returns_409(self, client):
        register_center(client)
        resp = client.post("/api/v1/treatment-centers/register", json=VALID_CENTER)
        assert resp.status_code == 409

    def test_invalid_state_code_returns_422(self, client):
        bad = {**VALID_CENTER, "license_number": "LIC-BAD", "state": "Colorado"}
        resp = client.post("/api/v1/treatment-centers/register", json=bad)
        assert resp.status_code == 422

    def test_invalid_npi_returns_422(self, client):
        bad = {**VALID_CENTER, "license_number": "LIC-BAD2", "npi_number": "123"}
        resp = client.post("/api/v1/treatment-centers/register", json=bad)
        assert resp.status_code == 422

    def test_starter_tier_is_default(self, client):
        payload = {**VALID_CENTER, "license_number": "LIC-STARTER"}
        payload.pop("subscription_tier", None)
        resp = client.post("/api/v1/treatment-centers/register", json=payload)
        assert resp.status_code == 201
        assert resp.json()["subscription_tier"] == "starter"


# ---------------------------------------------------------------------------
# /me (authenticated)
# ---------------------------------------------------------------------------

class TestGetMe:
    def test_get_me_with_valid_key(self, client):
        _, key = register_center(client)
        resp = client.get("/api/v1/treatment-centers/me", headers=auth(key))
        assert resp.status_code == 200
        assert resp.json()["name"] == VALID_CENTER["name"]

    def test_get_me_without_key_returns_422(self, client):
        resp = client.get("/api/v1/treatment-centers/me")
        assert resp.status_code == 422  # missing header

    def test_get_me_with_wrong_key_returns_401(self, client):
        register_center(client)
        resp = client.get("/api/v1/treatment-centers/me", headers=auth("stmp_wrong"))
        assert resp.status_code == 401


# ---------------------------------------------------------------------------
# Client enrollment
# ---------------------------------------------------------------------------

class TestClientEnrollment:
    def _create_user(self, db_session):
        from app.models.user import User
        u = User(
            anonymous_id="B" * 32,
            device_public_key=b"\x01" * 32,
            device_fingerprint="fp" + "1" * 62,
            jurisdiction_id="CO",
        )
        db_session.add(u)
        db_session.flush()
        return u

    def test_enroll_client_success(self, client, db_session):
        user = self._create_user(db_session)
        _, key = register_center(client)
        resp = client.post(
            "/api/v1/treatment-centers/clients/enroll",
            json={
                "anonymous_id": user.anonymous_id,
                "program_type": "IOP",
                "client_reference_hash": "r" * 64,
            },
            headers=auth(key),
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["program_type"] == "IOP"
        assert body["is_active"] is True

    def test_enroll_unknown_user_returns_404(self, client):
        _, key = register_center(client)
        resp = client.post(
            "/api/v1/treatment-centers/clients/enroll",
            json={
                "anonymous_id": "Z" * 32,
                "program_type": "PHP",
                "client_reference_hash": "r" * 64,
            },
            headers=auth(key),
        )
        assert resp.status_code == 404

    def test_duplicate_enrollment_returns_409(self, client, db_session):
        user = self._create_user(db_session)
        _, key = register_center(client)
        payload = {
            "anonymous_id": user.anonymous_id,
            "program_type": "MAT",
            "client_reference_hash": "r" * 64,
        }
        resp1 = client.post("/api/v1/treatment-centers/clients/enroll", json=payload, headers=auth(key))
        assert resp1.status_code == 201
        resp2 = client.post("/api/v1/treatment-centers/clients/enroll", json=payload, headers=auth(key))
        assert resp2.status_code == 409

    def test_invalid_program_type_returns_422(self, client, db_session):
        user = self._create_user(db_session)
        _, key = register_center(client)
        resp = client.post(
            "/api/v1/treatment-centers/clients/enroll",
            json={
                "anonymous_id": user.anonymous_id,
                "program_type": "BOOT_CAMP",
                "client_reference_hash": "r" * 64,
            },
            headers=auth(key),
        )
        assert resp.status_code == 422

    def test_list_clients_returns_enrolled(self, client, db_session):
        user = self._create_user(db_session)
        _, key = register_center(client)
        client.post(
            "/api/v1/treatment-centers/clients/enroll",
            json={
                "anonymous_id": user.anonymous_id,
                "program_type": "IOP",
                "client_reference_hash": "r" * 64,
            },
            headers=auth(key),
        )
        resp = client.get("/api/v1/treatment-centers/clients", headers=auth(key))
        assert resp.status_code == 200
        assert len(resp.json()) == 1

    def test_discharge_client(self, client, db_session):
        user = self._create_user(db_session)
        _, key = register_center(client)
        enroll_resp = client.post(
            "/api/v1/treatment-centers/clients/enroll",
            json={
                "anonymous_id": user.anonymous_id,
                "program_type": "outpatient",
                "client_reference_hash": "r" * 64,
            },
            headers=auth(key),
        )
        enrollment_id = enroll_resp.json()["id"]
        discharge_resp = client.post(
            f"/api/v1/treatment-centers/clients/{enrollment_id}/discharge",
            headers=auth(key),
        )
        assert discharge_resp.status_code == 200
        assert discharge_resp.json()["is_active"] is False

    def test_discharge_already_inactive_returns_409(self, client, db_session):
        user = self._create_user(db_session)
        _, key = register_center(client)
        enroll_resp = client.post(
            "/api/v1/treatment-centers/clients/enroll",
            json={
                "anonymous_id": user.anonymous_id,
                "program_type": "residential",
                "client_reference_hash": "r" * 64,
            },
            headers=auth(key),
        )
        enrollment_id = enroll_resp.json()["id"]
        client.post(f"/api/v1/treatment-centers/clients/{enrollment_id}/discharge", headers=auth(key))
        resp2 = client.post(f"/api/v1/treatment-centers/clients/{enrollment_id}/discharge", headers=auth(key))
        assert resp2.status_code == 409
