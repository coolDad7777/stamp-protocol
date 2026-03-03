"""
Authentication endpoints: register, login, refresh, logout, me.
"""
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from ...db.session import get_db_session_dep
from ...core.security import (
    get_password_hash,
    verify_password,
    create_access_token,
    create_refresh_token,
    verify_refresh_token,
)
from ...core.config import settings
from ...models.user import User, UserSession
from ..deps import get_current_user


router = APIRouter()

_bearer = HTTPBearer(auto_error=False)

# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=100, description="Unique username")
    email: EmailStr = Field(..., description="Email address")
    password: str = Field(..., min_length=8, description="Password (min 8 chars)")
    full_name: Optional[str] = Field(None, max_length=255, description="Display name")


class LoginRequest(BaseModel):
    email: EmailStr = Field(..., description="Email address")
    password: str = Field(..., description="Password")


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., description="Refresh token")


class TokenResponse(BaseModel):
    access_token: str = Field(..., description="JWT access token")
    refresh_token: str = Field(..., description="JWT refresh token")
    token_type: str = Field("bearer", description="Token type")
    expires_in: int = Field(..., description="Access token lifetime in seconds")


class UserResponse(BaseModel):
    id: str = Field(..., description="User ID")
    username: str = Field(..., description="Username")
    email: str = Field(..., description="Email address")
    full_name: Optional[str] = Field(None, description="Display name")
    is_sponsor: bool = Field(..., description="Whether the user is a sponsor")
    is_verified: bool = Field(..., description="Whether the account is verified")
    created_at: datetime = Field(..., description="Account creation timestamp")


class AuthResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _build_token_pair(user: User) -> tuple[str, str]:
    """Return (access_token, refresh_token) for a user."""
    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = create_refresh_token(data={"sub": str(user.id)})
    return access_token, refresh_token


def _persist_session(db: Session, user: User, access_token: str, refresh_token: str) -> UserSession:
    """Create or replace the UserSession row for this user."""
    # Remove any existing sessions for this user (single-session policy).
    # For multi-device support this can be keyed by device_id instead.
    db.query(UserSession).filter(UserSession.user_id == user.id).delete()

    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    session = UserSession(
        user_id=user.id,
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=expires_at,
        last_active=datetime.utcnow(),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def _user_response(user: User) -> UserResponse:
    return UserResponse(
        id=str(user.id),
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        is_sponsor=user.is_sponsor,
        is_verified=user.is_verified,
        created_at=user.created_at,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    request: RegisterRequest,
    db: Session = Depends(get_db_session_dep),
):
    """
    Create a new user account.

    Returns access + refresh tokens on success so the client can immediately
    start making authenticated requests without a second login round-trip.
    """
    # Check for duplicate username
    if db.query(User).filter(User.username == request.username).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already taken",
        )

    # Check for duplicate email
    if db.query(User).filter(User.email == request.email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    # Create user
    user = User(
        username=request.username,
        email=request.email,
        password_hash=get_password_hash(request.password),
        full_name=request.full_name,
        is_active=True,
        is_verified=False,
        is_sponsor=False,
        recovery_anonymous_id=str(uuid.uuid4()),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    access_token, refresh_token = _build_token_pair(user)
    _persist_session(db, user, access_token, refresh_token)

    return AuthResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=_user_response(user),
    )


@router.post("/login", response_model=AuthResponse)
async def login(
    request: LoginRequest,
    db: Session = Depends(get_db_session_dep),
):
    """
    Authenticate with email and password.

    Returns access + refresh tokens and basic user info.
    Returns HTTP 401 for any credential error (intentionally non-specific to
    avoid username-enumeration attacks).
    """
    user = db.query(User).filter(User.email == request.email).first()

    # Validate credentials — same error for missing user or wrong password
    if not user or not user.password_hash or not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    access_token, refresh_token = _build_token_pair(user)
    _persist_session(db, user, access_token, refresh_token)

    return AuthResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=_user_response(user),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: RefreshRequest,
    db: Session = Depends(get_db_session_dep),
):
    """
    Exchange a valid refresh token for a new access token (and rotate the
    refresh token at the same time to limit exposure window).
    """
    payload = verify_refresh_token(request.refresh_token)

    user_id: str = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    # Validate the token is still in the session store (prevents reuse after logout)
    session = (
        db.query(UserSession)
        .filter(
            UserSession.user_id == user_id,
            UserSession.refresh_token == request.refresh_token,
        )
        .first()
    )

    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token not found or already revoked",
        )

    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or deactivated",
        )

    # Issue new token pair and update session
    access_token, new_refresh_token = _build_token_pair(user)
    session.access_token = access_token
    session.refresh_token = new_refresh_token
    session.last_active = datetime.utcnow()
    db.commit()

    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
    db: Session = Depends(get_db_session_dep),
):
    """
    Invalidate the current session.  The client should discard both tokens.
    This endpoint succeeds even if the token is already invalid so that
    double-logout from the client side is idempotent.
    """
    if credentials is None:
        # Nothing to revoke
        return

    token = credentials.credentials

    # Delete the session that holds this access token
    db.query(UserSession).filter(
        UserSession.access_token == token
    ).delete()
    db.commit()


@router.get("/me", response_model=UserResponse)
async def me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's profile."""
    return _user_response(current_user)
