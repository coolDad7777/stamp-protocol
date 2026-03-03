import base64
import json
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
import jwt as pyjwt
from jwt.exceptions import InvalidTokenError
from passlib.context import CryptContext
from fastapi import HTTPException, status
from .config import settings
from .crypto import KeyManager


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify password against hash"""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Hash password"""
    return pwd_context.hash(password)


def _get_jwt_private_key():
    """Load Ed25519 private key object for JWT signing"""
    private_key_bytes = base64.urlsafe_b64decode(settings.JWT_PRIVATE_KEY)
    return KeyManager.load_ed25519_private_key(private_key_bytes)


def _get_jwt_public_key():
    """Load Ed25519 public key object for JWT verification"""
    public_key_bytes = base64.urlsafe_b64decode(settings.JWT_PUBLIC_KEY)
    return KeyManager.load_ed25519_public_key(public_key_bytes)


def create_access_token(
    data: Dict[str, Any], expires_delta: Optional[timedelta] = None
) -> str:
    """Create JWT access token signed with Ed25519"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        )

    to_encode.update({"exp": expire, "type": "access"})

    private_key = _get_jwt_private_key()
    encoded_jwt = pyjwt.encode(to_encode, private_key, algorithm="EdDSA")
    return encoded_jwt


def create_refresh_token(
    data: Dict[str, Any], expires_delta: Optional[timedelta] = None
) -> str:
    """Create JWT refresh token signed with Ed25519"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(
            days=settings.REFRESH_TOKEN_EXPIRE_DAYS
        )

    to_encode.update({"exp": expire, "type": "refresh"})

    private_key = _get_jwt_private_key()
    encoded_jwt = pyjwt.encode(to_encode, private_key, algorithm="EdDSA")
    return encoded_jwt


def verify_token(token: str) -> Dict[str, Any]:
    """Verify JWT access token and return payload"""
    try:
        public_key = _get_jwt_public_key()
        payload = pyjwt.decode(token, public_key, algorithms=["EdDSA"])

        if payload.get("type") != "access":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type"
            )

        return payload

    except InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )


def verify_refresh_token(token: str) -> Dict[str, Any]:
    """Verify JWT refresh token and return payload"""
    try:
        public_key = _get_jwt_public_key()
        payload = pyjwt.decode(token, public_key, algorithms=["EdDSA"])

        if payload.get("type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type"
            )

        return payload

    except InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
        )


def create_stamp_token(
    meeting_id: str, user_id: str, geohash: str, expires_at: datetime
) -> str:
    """Create a stamp token for meeting attendance.

    Token format: base64url(payload_str).base64url(ed25519_signature)
    where payload_str = 'meeting_id:user_id:geohash:exp_timestamp'
    """
    private_key_bytes = base64.urlsafe_b64decode(settings.STAMP_PRIVATE_KEY)
    private_key = KeyManager.load_ed25519_private_key(private_key_bytes)

    payload_str = f"{meeting_id}:{user_id}:{geohash}:{expires_at.timestamp()}"
    signature = private_key.sign(payload_str.encode())

    payload_b64 = base64.urlsafe_b64encode(payload_str.encode()).decode()
    signature_b64 = base64.urlsafe_b64encode(signature).decode()

    return f"{payload_b64}.{signature_b64}"


def verify_stamp_token(token: str) -> Dict[str, Any]:
    """Verify stamp token signature and expiry; return parsed payload."""
    try:
        parts = token.split(".")
        if len(parts) != 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid stamp token format",
            )

        payload_b64, signature_b64 = parts

        payload_bytes = base64.urlsafe_b64decode(payload_b64)
        payload_str = payload_bytes.decode()

        payload_parts = payload_str.split(":")
        if len(payload_parts) != 4:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid stamp payload format",
            )

        meeting_id, user_id, geohash, exp_timestamp = payload_parts

        # Use timezone-aware UTC for expiry comparison
        exp_datetime = datetime.fromtimestamp(float(exp_timestamp), tz=timezone.utc)
        if exp_datetime < datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Stamp token expired"
            )

        public_key_bytes = base64.urlsafe_b64decode(settings.STAMP_PUBLIC_KEY)
        public_key = KeyManager.load_ed25519_public_key(public_key_bytes)

        signature = base64.urlsafe_b64decode(signature_b64)

        # Raises InvalidSignature on bad signature
        public_key.verify(signature, payload_str.encode())

        return {
            "meeting_id": meeting_id,
            "user_id": user_id,
            "geohash": geohash,
            "expires_at": exp_datetime,
        }

    except HTTPException:
        raise
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid stamp token encoding",
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Stamp verification failed: {str(e)}",
        )
