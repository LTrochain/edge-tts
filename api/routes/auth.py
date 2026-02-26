"""
Authentication routes — admin dashboard login / logout / session management.
"""

import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from api.services.auth_service import create_access_token, decode_access_token

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Auth"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    username: str
    password: str


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/login", include_in_schema=False)
async def login(body: LoginRequest):
    """
    Authenticate with username + password.
    On success, sets an HttpOnly JWT cookie and returns 200.
    """
    from api.config import get_settings
    settings = get_settings()

    if body.username != settings.admin_username or body.password != settings.admin_password:
        logger.warning(f"Failed login attempt — user: {body.username!r}")
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = create_access_token(body.username)

    response = JSONResponse(content={"status": "ok", "username": body.username})
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,       # Not accessible via JS — protects against XSS
        samesite="lax",      # Protects against CSRF
        secure=False,        # Set True only if you enforce HTTPS at the proxy level
        max_age=settings.jwt_expire_minutes * 60,
        path="/",
    )
    logger.info(f"Admin login successful — user: {body.username!r}")
    return response


@router.post("/logout", include_in_schema=False)
async def logout():
    """Clear the session cookie."""
    response = JSONResponse(content={"status": "ok"})
    response.delete_cookie("access_token", path="/")
    return response


@router.get("/verify", include_in_schema=False)
async def verify_session(request: Request):
    """
    Verify the current session cookie.
    Returns 200 + {username} if valid, 401 otherwise.
    Used by the dashboard JS to check session on mount.
    """
    token = request.cookies.get("access_token")
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    username = decode_access_token(token)
    if not username:
        raise HTTPException(status_code=401, detail="Invalid or expired session")

    return {"status": "ok", "username": username}


@router.get("/token", include_in_schema=False)
async def get_api_token(request: Request):
    """
    Returns the master API key to an authenticated admin session.
    Allows the dashboard to auto-load the key without the user having to type it.
    """
    token = request.cookies.get("access_token")
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    username = decode_access_token(token)
    if not username:
        raise HTTPException(status_code=401, detail="Invalid or expired session")

    from api.config import get_settings
    settings = get_settings()
    return {"api_key": settings.master_api_key, "username": username}
