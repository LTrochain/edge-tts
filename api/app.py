"""
Main FastAPI application for Edge TTS API.
"""

import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown events."""
    logger.info("Starting Edge TTS API...")

    from api.config import get_settings, ensure_directories
    from api.database.connection import initialize_db
    from api.services.tts_service import EdgeTTSService

    settings = get_settings()
    ensure_directories()

    logger.info(f"Initializing database: {settings.database_url}")
    initialize_db(settings.database_url)

    # Pre-warm voice list cache
    logger.info("Pre-loading available voices from Edge TTS...")
    service = EdgeTTSService.get_instance()
    await service.initialize()
    voice_count = len(await service.list_voices())
    logger.info(f"Edge TTS ready — {voice_count} voices available")

    if settings.master_api_key:
        logger.info("Master API key configured from environment")

    logger.info(f"API ready on http://{settings.api_host}:{settings.api_port}")

    yield

    logger.info("Shutting down Edge TTS API...")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    from api.config import get_settings

    settings = get_settings()

    # Docs are disabled by default for security.
    # Set DOCS_ENABLED=true in env to enable them (still requires auth).
    docs_url     = "/docs"         if settings.docs_enabled else None
    redoc_url    = "/redoc"        if settings.docs_enabled else None
    openapi_url  = "/openapi.json" if settings.docs_enabled else None

    app = FastAPI(
        title=settings.api_title,
        description=settings.api_description,
        version=settings.api_version,
        lifespan=lifespan,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
    )

    # ── CORS ──────────────────────────────────────────────────────────────────────
    cors_origins = [o.strip() for o in settings.cors_origins.split(",")]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-Request-Id", "X-Processing-Time-Ms", "X-Audio-Duration-Ms"],
    )

    # ── Docs protection middleware (applied only when docs are enabled) ─────────
    if settings.docs_enabled:
        from starlette.middleware.base import BaseHTTPMiddleware
        from starlette.responses import JSONResponse as _JSONResponse

        _DOCS_PATHS = {"/docs", "/redoc", "/openapi.json"}

        class _ProtectDocsMiddleware(BaseHTTPMiddleware):
            async def dispatch(self, request, call_next):
                if request.url.path in _DOCS_PATHS:
                    from api.services.auth_service import decode_access_token as _decode
                    token = request.cookies.get("access_token")
                    master = request.headers.get("X-API-Key")
                    authorized = (
                        (token and bool(_decode(token)))
                        or (master and settings.master_api_key and master == settings.master_api_key)
                    )
                    if not authorized:
                        return _JSONResponse(
                            status_code=401,
                            content={"detail": "API documentation requires authentication. "
                                               "Sign in at /login or provide X-API-Key."},
                        )
                return await call_next(request)

        app.add_middleware(_ProtectDocsMiddleware)

    # ── Logging middleware ─────────────────────────────────────────────────────────

    from api.middleware.logging_middleware import RequestLoggingMiddleware
    app.add_middleware(RequestLoggingMiddleware)

    # ── Routers ──────────────────────────────────────────────────────────────────
    from api.routes.auth import router as auth_router
    from api.routes.health import router as health_router
    from api.routes.tts import router as tts_router
    from api.routes.admin import router as admin_router
    from api.routes.dashboard import router as dashboard_router

    app.include_router(auth_router)
    app.include_router(health_router)
    app.include_router(tts_router)
    app.include_router(admin_router)
    app.include_router(dashboard_router)

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception):
        logger.error(f"Unhandled exception: {exc}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Internal server error", "detail": str(exc)},
        )

    return app


app = create_app()
