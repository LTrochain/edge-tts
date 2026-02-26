"""
TTS routes — Edge TTS generation and streaming endpoints.
"""

import time
import logging
from typing import Optional

from fastapi import APIRouter, Form, Header, Depends, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.orm import Session

from api.database.connection import get_db
from api.database.repositories import (
    RequestLogRepository,
    VoiceUsageRepository,
    SessionRepository,
)
from api.services.tts_service import get_tts_service
from api.services.auth_service import get_optional_api_key
from api.middleware.rate_limiter import check_rate_limit
from api.schemas import VoiceInfo, VoiceListResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/tts", tags=["TTS"])


def _parse_rate(value: str) -> str:
    """Ensure rate string has %-sign. e.g. '+10' → '+10%'"""
    v = str(value)
    if not v.endswith("%"):
        v += "%"
    return v


def _parse_pitch(value: str) -> str:
    """Ensure pitch string has Hz suffix. e.g. '+5' → '+5Hz'"""
    v = str(value)
    if not v.endswith("Hz"):
        v += "Hz"
    return v


# ---------------------------------------------------------------------------
# Voices
# ---------------------------------------------------------------------------

@router.get("/voices", response_model=VoiceListResponse)
async def list_voices(db: Session = Depends(get_db)):
    """List all available Microsoft Edge TTS voices."""
    service = get_tts_service()
    raw_voices = await service.list_voices()

    voices = [
        VoiceInfo(
            id=v["ShortName"],
            name=v["ShortName"],
            display_name=v.get("FriendlyName", v["ShortName"]),
            gender=v.get("Gender", ""),
            locale=v.get("Locale", ""),
            language=v.get("Locale", "").split("-")[0] if v.get("Locale") else "",
        )
        for v in raw_voices
    ]

    return VoiceListResponse(voices=voices, total=len(voices))


# ---------------------------------------------------------------------------
# Generate (full audio)
# ---------------------------------------------------------------------------

@router.post("/generate")
async def generate_audio(
    request: Request,
    text: str = Form(..., description="Text to synthesize"),
    voice: str = Form("en-US-AriaNeural", description="Edge TTS voice name"),
    rate: str = Form("+0%", description="Speech rate, e.g. +10% or -5%"),
    volume: str = Form("+0%", description="Volume adjustment, e.g. +10%"),
    pitch: str = Form("+0Hz", description="Pitch adjustment, e.g. +5Hz"),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: Session = Depends(get_db),
):
    """
    Generate complete MP3 audio from text using Microsoft Edge TTS.

    Returns a downloadable MP3 file.
    """
    api_key_obj = None
    if x_api_key:
        api_key_obj = get_optional_api_key.__wrapped__(x_api_key, db) if hasattr(get_optional_api_key, "__wrapped__") else None
        from api.database.repositories import APIKeyRepository
        api_key_obj = APIKeyRepository.validate_key(db, x_api_key)
        if api_key_obj:
            check_rate_limit(db, api_key_obj)

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    log = RequestLogRepository.create(
        db=db,
        endpoint="/api/v1/tts/generate",
        method="POST",
        api_key_id=api_key_obj.id if api_key_obj else None,
        client_ip=client_ip,
        user_agent=user_agent,
        text_input=text,
        voice_used=voice,
        is_streaming=False,
    )

    start = time.time()
    try:
        service = get_tts_service()
        rate_str = _parse_rate(rate)
        pitch_str = _parse_pitch(pitch)

        audio_bytes = await service.generate(text, voice, rate=rate_str, volume=volume, pitch=pitch_str)

        processing_ms = (time.time() - start) * 1000

        RequestLogRepository.complete(
            db=db,
            request_id=log.request_id,
            status_code=200,
            audio_size_bytes=len(audio_bytes),
            processing_time_ms=processing_ms,
        )

        VoiceUsageRepository.increment(
            db=db,
            voice_name=voice,
            characters=len(text),
            api_key_id=api_key_obj.id if api_key_obj else None,
        )

        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={
                "Content-Disposition": f'attachment; filename="tts_output.mp3"',
                "X-Voice": voice,
                "X-Characters": str(len(text)),
                "X-Processing-Time-Ms": str(int(processing_ms)),
            },
        )

    except Exception as e:
        processing_ms = (time.time() - start) * 1000
        RequestLogRepository.complete(
            db=db,
            request_id=log.request_id,
            status_code=500,
            processing_time_ms=processing_ms,
            error_message=str(e),
        )
        logger.exception("TTS generation failed")
        raise HTTPException(status_code=500, detail=f"TTS generation failed: {e}")


# ---------------------------------------------------------------------------
# Stream (real-time MP3 chunks)
# ---------------------------------------------------------------------------

@router.post("/stream")
async def stream_audio(
    request: Request,
    text: str = Form(..., description="Text to synthesize"),
    voice: str = Form("en-US-AriaNeural", description="Edge TTS voice name"),
    rate: str = Form("+0%", description="Speech rate"),
    volume: str = Form("+0%", description="Volume adjustment"),
    pitch: str = Form("+0Hz", description="Pitch adjustment"),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: Session = Depends(get_db),
):
    """
    Stream MP3 audio chunks in real-time using Microsoft Edge TTS.

    Returns a streaming MP3 response — playback can start before full synthesis.
    """
    api_key_obj = None
    if x_api_key:
        from api.database.repositories import APIKeyRepository
        api_key_obj = APIKeyRepository.validate_key(db, x_api_key)
        if api_key_obj:
            check_rate_limit(db, api_key_obj)

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    log = RequestLogRepository.create(
        db=db,
        endpoint="/api/v1/tts/stream",
        method="POST",
        api_key_id=api_key_obj.id if api_key_obj else None,
        client_ip=client_ip,
        user_agent=user_agent,
        text_input=text,
        voice_used=voice,
        is_streaming=True,
    )

    start = time.time()
    first_chunk_time: Optional[float] = None
    service = get_tts_service()
    rate_str = _parse_rate(rate)
    pitch_str = _parse_pitch(pitch)

    async def chunk_generator():
        nonlocal first_chunk_time
        total_bytes = 0
        try:
            async for chunk in service.stream_chunks(text, voice, rate=rate_str, volume=volume, pitch=pitch_str):
                if first_chunk_time is None:
                    first_chunk_time = (time.time() - start) * 1000
                total_bytes += len(chunk)
                yield chunk

            processing_ms = (time.time() - start) * 1000
            RequestLogRepository.complete(
                db=db,
                request_id=log.request_id,
                status_code=200,
                audio_size_bytes=total_bytes,
                processing_time_ms=processing_ms,
                first_chunk_time_ms=first_chunk_time,
            )
            VoiceUsageRepository.increment(
                db=db,
                voice_name=voice,
                characters=len(text),
                api_key_id=api_key_obj.id if api_key_obj else None,
            )
        except Exception as e:
            processing_ms = (time.time() - start) * 1000
            RequestLogRepository.complete(
                db=db,
                request_id=log.request_id,
                status_code=500,
                processing_time_ms=processing_ms,
                error_message=str(e),
            )
            logger.exception("TTS streaming failed")

    return StreamingResponse(
        chunk_generator(),
        media_type="audio/mpeg",
        headers={
            "X-Voice": voice,
            "X-Characters": str(len(text)),
            "Cache-Control": "no-cache",
            "Transfer-Encoding": "chunked",
        },
    )
