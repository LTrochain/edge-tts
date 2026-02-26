"""
Authentication service — JWT session management + API key validation.
"""

from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException, Header, Depends, Request
from sqlalchemy.orm import Session

from api.database.connection import get_db
from api.database.repositories import APIKeyRepository
from api.database.models import APIKey


# ── JWT helpers ───────────────────────────────────────────────────────────────

def _jwt_secret() -> str:
    from api.config import get_settings
    return get_settings().jwt_secret


def create_access_token(username: str) -> str:
    """Create a signed JWT for an admin user."""
    from jose import jwt
    from api.config import get_settings
    settings = get_settings()
    expire = datetime.utcnow() + timedelta(minutes=settings.jwt_expire_minutes)
    return jwt.encode({"sub": username, "exp": expire}, _jwt_secret(), algorithm="HS256")


def decode_access_token(token: str) -> Optional[str]:
    """Decode and verify a JWT. Returns the username or None if invalid/expired."""
    try:
        from jose import jwt, JWTError
        payload = jwt.decode(token, _jwt_secret(), algorithms=["HS256"])
        return payload.get("sub")
    except Exception:
        return None


# ── Dashboard session dependency ──────────────────────────────────────────────

def require_admin_session(request: Request) -> str:
    """
    FastAPI dependency: verifies the JWT HttpOnly cookie.
    Returns the username if valid, raises 401 otherwise.
    """
    token = request.cookies.get("access_token")
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    username = decode_access_token(token)
    if not username:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    return username


# ── API key dependencies ───────────────────────────────────────────────────────

def get_api_key_from_header(
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> APIKey:
    """Validates any active user API key (not the master key)."""
    if not x_api_key:
        raise HTTPException(
            status_code=401,
            detail="API key required. Provide the X-API-Key header.",
            headers={"WWW-Authenticate": "API-Key"},
        )
    api_key = APIKeyRepository.validate_key(db, x_api_key)
    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired API key.",
            headers={"WWW-Authenticate": "API-Key"},
        )
    return api_key


def get_optional_api_key(
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> Optional[APIKey]:
    """Optional API key — returns None if the header is absent."""
    if not x_api_key:
        return None
    api_key = APIKeyRepository.validate_key(db, x_api_key)
    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired API key.",
            headers={"WWW-Authenticate": "API-Key"},
        )
    return api_key


def require_master_key(
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> APIKey:
    """
    Accepts either:
      - the master API key (unlimited, id=0), or
      - any valid user API key (rate-limited).
    Raises 401 if neither is provided or valid.
    """
    if not x_api_key:
        raise HTTPException(
            status_code=401,
            detail="API key required. Provide the X-API-Key header.",
            headers={"WWW-Authenticate": "API-Key"},
        )
    from api.config import get_settings
    settings = get_settings()

    if settings.master_api_key and x_api_key == settings.master_api_key:
        # Return a synthetic APIKey object for the master key
        return APIKey(
            id=0,
            key=x_api_key,
            name="Master Key",
            is_active=True,
            rate_limit=100_000,
            rate_window=60,
        )

    # Fall back to validating a regular user API key
    return get_api_key_from_header(x_api_key, db)


def log_api_key_id(api_key_obj: APIKey) -> Optional[int]:
    """Returns None for the master key (id=0), otherwise returns the real FK id."""
    return None if api_key_obj.id <= 0 else api_key_obj.id
