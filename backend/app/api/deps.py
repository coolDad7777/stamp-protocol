"""
Shared FastAPI dependency functions for authentication and database access.
"""
import uuid
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from ..db.session import get_db_session_dep
from ..core.security import verify_token
from ..models.user import User

# Bearer token extractor — auto_error=True returns 403 when header is absent,
# which is slightly misleading; we handle the 401 manually below.
_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
    db: Session = Depends(get_db_session_dep),
) -> User:
    """
    Verify the Bearer JWT in the Authorization header and return the
    corresponding User row from the database.

    Raises HTTP 401 when:
    - The Authorization header is missing or malformed
    - The JWT signature is invalid or the token has expired
    - The 'sub' claim does not correspond to an active user
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header missing",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    # verify_token raises HTTP 401 on any JWT problem
    payload = verify_token(token)

    user_id: str = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: missing subject",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = (
        db.query(User)
        .filter(User.id == uuid.UUID(user_id), User.is_active == True)
        .first()
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or deactivated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user
