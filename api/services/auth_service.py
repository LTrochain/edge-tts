"""
Authentication service for API key management.
"""

from typing import Optional
from fastapi import HTTPException, Header, Depends
from sqlalchemy.orm import Session

from api.database.connection import get_db
from api.database.repositories import APIKeyRepository
from api.database.models import APIKey


def get_api_key_from_header(
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: Session = Depends(get_db)
) -> APIKey:
    if not x_api_key:
        raise HTTPException(
            status_code=401,
            detail="API key required. Provide X-API-Key header.",
            headers={"WWW-Authenticate": "API-Key"}
        )

    api_key = APIKeyRepository.validate_key(db, x_api_key)

    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired API key.",
            headers={"WWW-Authenticate": "API-Key"}
        )

    return api_key


def get_optional_api_key(
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: Session = Depends(get_db)
) -> Optional[APIKey]:
    if not x_api_key:
        return None

    api_key = APIKeyRepository.validate_key(db, x_api_key)

    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired API key.",
            headers={"WWW-Authenticate": "API-Key"}
        )

    return api_key


def require_master_key(
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: Session = Depends(get_db)
) -> APIKey:
    from api.config import get_settings
    settings = get_settings()

    if settings.master_api_key and x_api_key == settings.master_api_key:
        return APIKey(
            id=0,
            key=x_api_key,
            name="Master Key",
            is_active=True,
            rate_limit=100000,
            rate_window=60
        )

    api_key = get_api_key_from_header(x_api_key, db)

    return api_key
