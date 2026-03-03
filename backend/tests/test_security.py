"""
Unit tests for app.core.security - password hashing, JWT tokens, and stamp tokens.
"""

import pytest
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException

from app.core.security import (
    create_access_token,
    create_refresh_token,
    create_stamp_token,
    get_password_hash,
    verify_password,
    verify_refresh_token,
    verify_stamp_token,
    verify_token,
)


class TestPasswordHashing:
    def test_hash_returns_string(self):
        hashed = get_password_hash("mypassword")
        assert isinstance(hashed, str)
        assert hashed != "mypassword"

    def test_verify_correct_password(self):
        hashed = get_password_hash("correct_password")
        assert verify_password("correct_password", hashed) is True

    def test_verify_wrong_password(self):
        hashed = get_password_hash("correct_password")
        assert verify_password("wrong_password", hashed) is False

    def test_different_hashes_for_same_password(self):
        # bcrypt uses random salt so hashes differ
        h1 = get_password_hash("same")
        h2 = get_password_hash("same")
        assert h1 != h2

    def test_empty_string_password(self):
        hashed = get_password_hash("")
        assert verify_password("", hashed) is True

    def test_unicode_password(self):
        password = "passphr@se-with-unicod\u00e9"
        hashed = get_password_hash(password)
        assert verify_password(password, hashed) is True


class TestAccessToken:
    def test_create_and_verify_access_token(self):
        token = create_access_token({"sub": "user123"})
        assert isinstance(token, str)
        payload = verify_token(token)
        assert payload["sub"] == "user123"
        assert payload["type"] == "access"

    def test_access_token_with_custom_expiry(self):
        token = create_access_token({"sub": "u1"}, expires_delta=timedelta(hours=2))
        payload = verify_token(token)
        assert payload["sub"] == "u1"

    def test_access_token_contains_exp(self):
        token = create_access_token({"sub": "u1"})
        payload = verify_token(token)
        assert "exp" in payload

    def test_expired_access_token_raises(self):
        token = create_access_token(
            {"sub": "u1"}, expires_delta=timedelta(seconds=-1)
        )
        with pytest.raises(HTTPException) as exc_info:
            verify_token(token)
        assert exc_info.value.status_code == 401

    def test_tampered_access_token_raises(self):
        token = create_access_token({"sub": "u1"})
        tampered = token[:-10] + "XXXXXXXXXXX"
        with pytest.raises(HTTPException) as exc_info:
            verify_token(tampered)
        assert exc_info.value.status_code == 401

    def test_refresh_token_fails_access_verification(self):
        # A refresh token should not pass access token verification
        refresh_token = create_refresh_token({"sub": "u1"})
        with pytest.raises(HTTPException) as exc_info:
            verify_token(refresh_token)
        assert exc_info.value.status_code == 401

    def test_garbage_token_raises(self):
        with pytest.raises(HTTPException) as exc_info:
            verify_token("not.a.real.token")
        assert exc_info.value.status_code == 401


class TestRefreshToken:
    def test_create_and_verify_refresh_token(self):
        token = create_refresh_token({"sub": "user456"})
        payload = verify_refresh_token(token)
        assert payload["sub"] == "user456"
        assert payload["type"] == "refresh"

    def test_expired_refresh_token_raises(self):
        token = create_refresh_token(
            {"sub": "u1"}, expires_delta=timedelta(seconds=-1)
        )
        with pytest.raises(HTTPException) as exc_info:
            verify_refresh_token(token)
        assert exc_info.value.status_code == 401

    def test_access_token_fails_refresh_verification(self):
        access_token = create_access_token({"sub": "u1"})
        with pytest.raises(HTTPException) as exc_info:
            verify_refresh_token(access_token)
        assert exc_info.value.status_code == 401


class TestStampToken:
    def _future_expires(self, hours: int = 1) -> datetime:
        return datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=hours)

    def test_create_and_verify_stamp_token(self):
        expires = self._future_expires(1)
        token = create_stamp_token("meet001", "user001", "dqcjqcp", expires)
        assert isinstance(token, str)
        assert "." in token

        payload = verify_stamp_token(token)
        assert payload["meeting_id"] == "meet001"
        assert payload["user_id"] == "user001"
        assert payload["geohash"] == "dqcjqcp"

    def test_expired_stamp_token_raises(self):
        expires = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)
        token = create_stamp_token("meet001", "user001", "dqcjqcp", expires)
        with pytest.raises(HTTPException) as exc_info:
            verify_stamp_token(token)
        assert exc_info.value.status_code == 401
        assert "expired" in exc_info.value.detail.lower()

    def test_tampered_stamp_token_raises(self):
        expires = self._future_expires(1)
        token = create_stamp_token("meet001", "user001", "dqcjqcp", expires)
        # Tamper with the signature part
        parts = token.split(".")
        tampered = parts[0] + "." + "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
        with pytest.raises(HTTPException) as exc_info:
            verify_stamp_token(tampered)
        assert exc_info.value.status_code == 401

    def test_malformed_stamp_token_no_dot_raises(self):
        with pytest.raises(HTTPException) as exc_info:
            verify_stamp_token("nodotintoken")
        assert exc_info.value.status_code == 400

    def test_malformed_payload_wrong_parts_raises(self):
        import base64
        # Valid base64 but wrong number of colon-separated parts
        bad_payload = base64.urlsafe_b64encode(b"only:two").decode()
        bad_sig = base64.urlsafe_b64encode(b"x" * 64).decode()
        with pytest.raises(HTTPException) as exc_info:
            verify_stamp_token(f"{bad_payload}.{bad_sig}")
        assert exc_info.value.status_code in (400, 401)

    def test_stamp_token_payload_contains_expires_at(self):
        expires = self._future_expires(2)
        token = create_stamp_token("m1", "u1", "abc", expires)
        payload = verify_stamp_token(token)
        assert "expires_at" in payload

    def test_stamp_token_uniqueness(self):
        expires = self._future_expires(1)
        t1 = create_stamp_token("m1", "u1", "gh1", expires)
        t2 = create_stamp_token("m1", "u1", "gh1", expires)
        # Same input => same deterministic token (Ed25519 is deterministic)
        assert t1 == t2
