"""
Admin routes for API key management and statistics.
"""

from datetime import datetime
from typing import Optional, List
import logging

from fastapi import APIRouter, HTTPException, Depends, Header, Query
from sqlalchemy.orm import Session

from api.database.connection import get_db
from api.database.repositories import (
    APIKeyRepository, RequestLogRepository,
    VoiceUsageRepository, SessionRepository,
    SystemMetricsRepository
)
from api.schemas import (
    APIKeyCreate, APIKeyResponse, APIKeyCreatedResponse, APIKeyListResponse,
    UsageStatsResponse, DashboardStats, HourlyStats, VoiceUsageStats,
    RequestLogResponse, RequestLogListResponse,
    ErrorResponse
)
from api.services.auth_service import require_master_key, get_api_key_from_header

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/admin", tags=["Admin"])


# ============== API Key Management ==============

@router.post("/keys", response_model=APIKeyCreatedResponse)
async def create_api_key(
    body: APIKeyCreate,
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: Session = Depends(get_db)
):
    """
    Create a new API key.

    **Requires master API key authentication.**
    """
    from api.config import get_settings
    settings = get_settings()

    if settings.master_api_key and x_api_key != settings.master_api_key:
        raise HTTPException(status_code=403, detail="Master API key required")

    api_key, plain_key = APIKeyRepository.create(
        db=db,
        name=body.name,
        description=body.description,
        expires_in_days=body.expires_in_days,
        rate_limit=body.rate_limit,
        rate_window=body.rate_window
    )

    return APIKeyCreatedResponse(
        id=api_key.id,
        name=api_key.name,
        api_key=plain_key,
        description=api_key.description,
        created_at=api_key.created_at,
        expires_at=api_key.expires_at,
        rate_limit=api_key.rate_limit,
        rate_window=api_key.rate_window
    )


@router.get("/keys", response_model=APIKeyListResponse)
async def list_api_keys(
    include_inactive: bool = Query(False, description="Include deactivated keys"),
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: Session = Depends(get_db)
):
    """List all API keys. **Requires master API key authentication.**"""
    from api.config import get_settings
    settings = get_settings()

    if settings.master_api_key and x_api_key != settings.master_api_key:
        raise HTTPException(status_code=403, detail="Master API key required")

    keys = APIKeyRepository.get_all(db, include_inactive=include_inactive)

    return APIKeyListResponse(
        keys=[
            APIKeyResponse(
                id=k.id,
                name=k.name,
                description=k.description,
                created_at=k.created_at,
                expires_at=k.expires_at,
                is_active=k.is_active,
                rate_limit=k.rate_limit,
                rate_window=k.rate_window
            )
            for k in keys
        ],
        total=len(keys)
    )


@router.delete("/keys/{key_id}")
async def deactivate_api_key(
    key_id: int,
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: Session = Depends(get_db)
):
    """Deactivate an API key. **Requires master API key authentication.**"""
    from api.config import get_settings
    settings = get_settings()

    if settings.master_api_key and x_api_key != settings.master_api_key:
        raise HTTPException(status_code=403, detail="Master API key required")

    success = APIKeyRepository.deactivate(db, key_id)

    if not success:
        raise HTTPException(status_code=404, detail="API key not found")

    return {"message": "API key deactivated successfully"}


@router.get("/keys/{key_id}/usage")
async def get_api_key_usage(
    key_id: int,
    days: int = Query(30, ge=1, le=365, description="Number of days to include"),
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: Session = Depends(get_db)
):
    """Get usage statistics for a specific API key."""
    from api.config import get_settings
    settings = get_settings()

    api_key = APIKeyRepository.get_by_key(db, x_api_key)
    is_master = settings.master_api_key and x_api_key == settings.master_api_key
    is_own_key = api_key and api_key.id == key_id

    if not (is_master or is_own_key):
        raise HTTPException(status_code=403, detail="Access denied")

    stats = RequestLogRepository.get_stats(db, hours=days * 24)
    return stats


# ============== Statistics ==============

@router.get("/stats", response_model=UsageStatsResponse)
async def get_usage_statistics(
    hours: int = Query(24, ge=1, le=720, description="Hours of data to include"),
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: Session = Depends(get_db)
):
    """Get overall usage statistics. **Requires master API key authentication.**"""
    from api.config import get_settings
    settings = get_settings()

    if settings.master_api_key and x_api_key != settings.master_api_key:
        raise HTTPException(status_code=403, detail="Master API key required")

    stats = RequestLogRepository.get_stats(db, hours=hours)
    stats['period_hours'] = hours

    return UsageStatsResponse(**stats)


@router.get("/stats/hourly", response_model=List[HourlyStats])
async def get_hourly_statistics(
    hours: int = Query(24, ge=1, le=168, description="Hours of data to include"),
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: Session = Depends(get_db)
):
    """Get hourly statistics for charts. **Requires master API key authentication.**"""
    from api.config import get_settings
    settings = get_settings()

    if settings.master_api_key and x_api_key != settings.master_api_key:
        raise HTTPException(status_code=403, detail="Master API key required")

    stats = RequestLogRepository.get_hourly_stats(db, hours=hours)

    return [HourlyStats(**s) for s in stats]


@router.get("/stats/voices", response_model=List[VoiceUsageStats])
async def get_voice_statistics(
    days: int = Query(30, ge=1, le=365, description="Days of data to include"),
    limit: int = Query(10, ge=1, le=50, description="Number of voices to return"),
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: Session = Depends(get_db)
):
    """Get voice usage statistics. **Requires master API key authentication.**"""
    from api.config import get_settings
    settings = get_settings()

    if settings.master_api_key and x_api_key != settings.master_api_key:
        raise HTTPException(status_code=403, detail="Master API key required")

    stats = VoiceUsageRepository.get_popular_voices(db, days=days, limit=limit)

    return [VoiceUsageStats(**s) for s in stats]


@router.get("/stats/dashboard", response_model=DashboardStats)
async def get_dashboard_stats(
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: Session = Depends(get_db)
):
    """
    Get complete dashboard statistics in a single call.

    **Requires master API key authentication.**
    """
    from api.config import get_settings
    settings = get_settings()

    if settings.master_api_key and x_api_key != settings.master_api_key:
        raise HTTPException(status_code=403, detail="Master API key required")

    overview_stats = RequestLogRepository.get_stats(db, hours=24)
    overview_stats['period_hours'] = 24

    hourly_stats = RequestLogRepository.get_hourly_stats(db, hours=24)
    popular_voices = VoiceUsageRepository.get_popular_voices(db, days=30, limit=10)
    active_sessions = SessionRepository.get_session_count(db, minutes=30)

    return DashboardStats(
        overview=UsageStatsResponse(**overview_stats),
        hourly_stats=[HourlyStats(**s) for s in hourly_stats],
        popular_voices=[VoiceUsageStats(**s) for s in popular_voices],
        active_sessions=active_sessions,
        system_healthy=True
    )


# ============== Request Logs ==============

@router.get("/logs", response_model=RequestLogListResponse)
async def get_request_logs(
    limit: int = Query(100, ge=1, le=1000, description="Number of logs to return"),
    api_key_id: Optional[int] = Query(None, description="Filter by API key ID"),
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: Session = Depends(get_db)
):
    """Get recent request logs. **Requires master API key authentication.**"""
    from api.config import get_settings
    settings = get_settings()

    if settings.master_api_key and x_api_key != settings.master_api_key:
        raise HTTPException(status_code=403, detail="Master API key required")

    logs = RequestLogRepository.get_recent(db, limit=limit, api_key_id=api_key_id)

    return RequestLogListResponse(
        logs=[
            RequestLogResponse(
                request_id=log.request_id,
                endpoint=log.endpoint,
                method=log.method,
                client_ip=log.client_ip,
                text_length=log.text_length,
                voice_used=log.voice_used,
                is_streaming=log.is_streaming,
                status_code=log.status_code,
                audio_duration_ms=log.audio_duration_ms,
                processing_time_ms=log.processing_time_ms,
                created_at=log.created_at,
                is_error=log.is_error,
                error_message=log.error_message
            )
            for log in logs
        ],
        total=len(logs)
    )
