"""
Dashboard and login UI routes.
"""

import logging
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from api.services.auth_service import decode_access_token

logger = logging.getLogger(__name__)

router = APIRouter(tags=["UI"])

STATIC = Path(__file__).parent.parent / "static"


@router.get("/login", response_class=HTMLResponse, include_in_schema=False)
async def login_page():
    """Serve the login page (public)."""
    path = STATIC / "login.html"
    if path.exists():
        return HTMLResponse(content=path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>Login page not found</h1>", status_code=404)


@router.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
async def dashboard(request: Request):
    """Serve the admin dashboard. Redirects to /login if not authenticated."""
    token = request.cookies.get("access_token")
    if not token or not decode_access_token(token):
        return RedirectResponse(url="/login", status_code=302)
    path = STATIC / "dashboard.html"
    if path.exists():
        return HTMLResponse(content=path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>Dashboard not found</h1>", status_code=404)
