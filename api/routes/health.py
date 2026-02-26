"""
Health check routes.
"""

import logging
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from api.database.connection import get_db
from api.database.repositories import SessionRepository
from api.schemas import HealthResponse
from api.services.tts_service import get_tts_service

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(db: Session = Depends(get_db)):
    """Service health check."""
    service = get_tts_service()
    active_sessions = SessionRepository.get_session_count(db, minutes=30)

    return HealthResponse(
        status="ok",
        model_loaded=True,          # Edge TTS is always available (cloud API)
        voices_cached=service.voices_cached,
        active_sessions=active_sessions,
        version="1.0.0",
    )


@router.get("/")
async def root():
    return {
        "service": "Edge TTS API",
        "provider": "Microsoft Edge TTS",
        "docs": "/docs",
        "dashboard": "/dashboard",
        "health": "/health",
    }


@router.get("/ping")
async def ping():
    return {"pong": True}
