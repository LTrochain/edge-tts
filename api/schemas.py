"""
Pydantic schemas for API request/response models.
"""

from datetime import datetime
from typing import Optional, List, Any, Dict
from pydantic import BaseModel, Field


# ============== TTS Request/Response Models ==============

class TTSRequest(BaseModel):
    """Request model for text-to-speech generation."""
    text: str = Field(..., min_length=1, max_length=50000, description="Text to convert to speech")
    voice: str = Field(default="en-US-AriaNeural", description="Edge TTS voice name")
    rate: str = Field(default="+0%", description="Speech rate adjustment (e.g. +10%, -20%)")
    volume: str = Field(default="+0%", description="Volume adjustment (e.g. +10%, -20%)")
    pitch: str = Field(default="+0Hz", description="Pitch adjustment (e.g. +50Hz, -10Hz)")


class TTSStreamRequest(BaseModel):
    """Request model for streaming text-to-speech generation."""
    text: str = Field(..., min_length=1, max_length=50000)
    voice: str = Field(default="en-US-AriaNeural")
    rate: str = Field(default="+0%")
    volume: str = Field(default="+0%")
    pitch: str = Field(default="+0Hz")


class TTSResponse(BaseModel):
    """Response model for TTS metadata."""
    request_id: str
    text_length: int
    voice: str
    processing_time_ms: Optional[float] = None
    audio_format: str = "mp3"


# ============== Voice Models ==============

class VoiceInfo(BaseModel):
    """Information about an available Edge TTS voice."""
    id: str
    name: str
    display_name: Optional[str] = None
    gender: str = ""
    locale: str = ""
    language: str = ""
    source: str = "edge-tts"


class VoiceListResponse(BaseModel):
    """Response model for listing available voices."""
    voices: List[VoiceInfo]
    total: int


class VoiceUploadResponse(BaseModel):
    """Response for custom voice upload (not applicable in Edge TTS)."""
    voice_id: str
    name: str
    message: str


# ============== API Key Models ==============

class APIKeyCreate(BaseModel):
    """Request model for creating an API key."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    expires_in_days: Optional[int] = Field(None, ge=1, le=3650)
    rate_limit: int = Field(default=100, ge=1, le=10000)
    rate_window: int = Field(default=60, ge=1, le=3600)


class APIKeyResponse(BaseModel):
    """Response model for API key."""
    id: int
    name: str
    description: Optional[str]
    created_at: datetime
    expires_at: Optional[datetime]
    is_active: bool
    rate_limit: int
    rate_window: int


class APIKeyCreatedResponse(BaseModel):
    """Response when a new API key is created."""
    id: int
    name: str
    api_key: str
    description: Optional[str]
    created_at: datetime
    expires_at: Optional[datetime]
    rate_limit: int
    rate_window: int
    message: str = "Store this API key securely. It won't be shown again."


class APIKeyListResponse(BaseModel):
    """Response for listing API keys."""
    keys: List[APIKeyResponse]
    total: int


# ============== Statistics Models ==============

class UsageStatsResponse(BaseModel):
    total_requests: int
    successful_requests: int
    failed_requests: int
    success_rate: float
    total_characters: int
    total_audio_duration_ms: int
    total_audio_size_bytes: int
    avg_processing_time_ms: float
    avg_first_chunk_time_ms: float
    unique_ips: int
    streaming_requests: int
    full_audio_requests: int
    period_hours: int
    error_count: int = 0
    streaming_count: int = 0


class HourlyStats(BaseModel):
    hour: str
    requests: int
    characters: int
    avg_time_ms: float
    errors: int = 0


class VoiceUsageStats(BaseModel):
    voice_name: str
    total_usage: int
    total_characters: int


class DashboardStats(BaseModel):
    overview: UsageStatsResponse
    hourly_stats: List[HourlyStats]
    popular_voices: List[VoiceUsageStats]
    active_sessions: int
    system_healthy: bool


class RequestLogResponse(BaseModel):
    request_id: str
    endpoint: str
    method: str
    client_ip: Optional[str]
    text_length: Optional[int]
    voice_used: Optional[str]
    is_streaming: bool
    status_code: Optional[int]
    audio_duration_ms: Optional[int]
    processing_time_ms: Optional[float]
    created_at: datetime
    is_error: bool
    error_message: Optional[str]


class RequestLogListResponse(BaseModel):
    logs: List[RequestLogResponse]
    total: int


class HealthResponse(BaseModel):
    status: str
    version: str
    model_loaded: bool
    database_connected: bool = True
    uptime_seconds: float = 0.0
    voices_cached: int = 0
    active_sessions: int = 0


class ErrorResponse(BaseModel):
    error: str
    detail: Optional[str] = None
    request_id: Optional[str] = None


class ValidationErrorResponse(BaseModel):
    error: str = "Validation Error"
    details: List[Dict[str, Any]]


class SessionInfo(BaseModel):
    session_id: str
    created_at: datetime
    last_activity: datetime
    is_active: bool
    request_count: int


class SessionListResponse(BaseModel):
    sessions: List[SessionInfo]
    total: int
    active_count: int
