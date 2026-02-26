"""
Repository classes for database operations.
"""

import secrets
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from sqlalchemy import func
from sqlalchemy.orm import Session

from api.database.models import (
    APIKey,
    Session as SessionModel,
    RequestLog,
    UsageStats,
    VoiceUsage,
    SystemMetrics,
)


class APIKeyRepository:
    @staticmethod
    def generate_key() -> str:
        return secrets.token_urlsafe(32)

    @staticmethod
    def create(
        db: Session,
        name: str,
        description: Optional[str] = None,
        expires_in_days: Optional[int] = None,
        rate_limit: int = 100,
        rate_window: int = 60,
    ) -> tuple[APIKey, str]:
        plain_key = APIKeyRepository.generate_key()
        api_key = APIKey(
            key=plain_key,
            name=name,
            description=description,
            rate_limit=rate_limit,
            rate_window=rate_window,
            expires_at=datetime.utcnow() + timedelta(days=expires_in_days) if expires_in_days else None,
        )
        db.add(api_key)
        db.commit()
        db.refresh(api_key)
        return api_key, plain_key

    @staticmethod
    def get_by_key(db: Session, key: str) -> Optional[APIKey]:
        return db.query(APIKey).filter(APIKey.key == key).first()

    @staticmethod
    def get_by_id(db: Session, key_id: int) -> Optional[APIKey]:
        return db.query(APIKey).filter(APIKey.id == key_id).first()

    @staticmethod
    def get_all(db: Session, include_inactive: bool = False) -> List[APIKey]:
        query = db.query(APIKey)
        if not include_inactive:
            query = query.filter(APIKey.is_active == True)
        return query.all()

    @staticmethod
    def validate_key(db: Session, key: str) -> Optional[APIKey]:
        api_key = APIKeyRepository.get_by_key(db, key)
        if not api_key:
            return None
        if not api_key.is_active:
            return None
        if api_key.expires_at and api_key.expires_at < datetime.utcnow():
            return None
        return api_key

    @staticmethod
    def deactivate(db: Session, key_id: int) -> bool:
        api_key = db.query(APIKey).filter(APIKey.id == key_id).first()
        if api_key:
            api_key.is_active = False
            db.commit()
            return True
        return False


class SessionRepository:
    @staticmethod
    def generate_session_id() -> str:
        return secrets.token_urlsafe(32)

    @staticmethod
    def create(
        db: Session,
        api_key_id: Optional[int] = None,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> SessionModel:
        session = SessionModel(
            session_id=SessionRepository.generate_session_id(),
            api_key_id=api_key_id,
            client_ip=client_ip,
            user_agent=user_agent,
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        return session

    @staticmethod
    def get_by_session_id(db: Session, session_id: str) -> Optional[SessionModel]:
        return db.query(SessionModel).filter(SessionModel.session_id == session_id).first()

    @staticmethod
    def update_activity(db: Session, session_id: str) -> None:
        session = SessionRepository.get_by_session_id(db, session_id)
        if session:
            session.last_activity = datetime.utcnow()
            db.commit()

    @staticmethod
    def get_session_count(db: Session, minutes: int = 30) -> int:
        since = datetime.utcnow() - timedelta(minutes=minutes)
        return db.query(SessionModel).filter(
            SessionModel.last_activity >= since,
            SessionModel.is_active == True,
        ).count()


class RequestLogRepository:
    @staticmethod
    def generate_request_id() -> str:
        return secrets.token_urlsafe(16)

    @staticmethod
    def create(
        db: Session,
        endpoint: str,
        method: str,
        api_key_id: Optional[int] = None,
        session_id: Optional[int] = None,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
        text_input: Optional[str] = None,
        voice_used: Optional[str] = None,
        is_streaming: bool = False,
    ) -> RequestLog:
        log = RequestLog(
            request_id=RequestLogRepository.generate_request_id(),
            api_key_id=api_key_id,
            session_id=session_id,
            endpoint=endpoint,
            method=method,
            client_ip=client_ip,
            user_agent=user_agent,
            text_input=text_input,
            text_length=len(text_input) if text_input else None,
            voice_used=voice_used,
            is_streaming=is_streaming,
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        return log

    @staticmethod
    def complete(
        db: Session,
        request_id: str,
        status_code: int,
        audio_duration_ms: Optional[int] = None,
        audio_size_bytes: Optional[int] = None,
        processing_time_ms: Optional[float] = None,
        first_chunk_time_ms: Optional[float] = None,
        error_message: Optional[str] = None,
    ) -> None:
        log = db.query(RequestLog).filter(RequestLog.request_id == request_id).first()
        if log:
            log.status_code = status_code
            log.audio_duration_ms = audio_duration_ms
            log.audio_size_bytes = audio_size_bytes
            log.processing_time_ms = processing_time_ms
            log.first_chunk_time_ms = first_chunk_time_ms
            log.completed_at = datetime.utcnow()
            log.error_message = error_message
            log.is_error = error_message is not None
            db.commit()

    @staticmethod
    def get_recent(db: Session, limit: int = 100, api_key_id: Optional[int] = None) -> List[RequestLog]:
        query = db.query(RequestLog).order_by(RequestLog.created_at.desc())
        if api_key_id:
            query = query.filter(RequestLog.api_key_id == api_key_id)
        return query.limit(limit).all()

    @staticmethod
    def get_stats(db: Session, hours: int = 24, api_key_id: Optional[int] = None) -> Dict[str, Any]:
        since = datetime.utcnow() - timedelta(hours=hours)
        query = db.query(
            func.count(RequestLog.id).label("total_requests"),
            func.count(RequestLog.id).filter(RequestLog.is_error == False).label("successful_requests"),
            func.count(RequestLog.id).filter(RequestLog.is_error == True).label("failed_requests"),
            func.sum(RequestLog.text_length).label("total_characters"),
            func.sum(RequestLog.audio_duration_ms).label("total_audio_ms"),
            func.sum(RequestLog.audio_size_bytes).label("total_audio_bytes"),
            func.avg(RequestLog.processing_time_ms).label("avg_processing_ms"),
            func.avg(RequestLog.first_chunk_time_ms).label("avg_first_chunk_ms"),
            func.count(func.distinct(RequestLog.client_ip)).label("unique_ips"),
            func.count(RequestLog.id).filter(RequestLog.is_streaming == True).label("streaming_requests"),
            func.count(RequestLog.id).filter(RequestLog.is_streaming == False).label("full_audio_requests"),
        ).filter(RequestLog.created_at >= since)

        if api_key_id:
            query = query.filter(RequestLog.api_key_id == api_key_id)

        stats = query.first()
        return {
            "total_requests": stats.total_requests or 0,
            "successful_requests": stats.successful_requests or 0,
            "failed_requests": stats.failed_requests or 0,
            "success_rate": round((stats.successful_requests or 0) / max(stats.total_requests or 1, 1) * 100, 2),
            "total_characters": stats.total_characters or 0,
            "total_audio_duration_ms": stats.total_audio_ms or 0,
            "total_audio_size_bytes": stats.total_audio_bytes or 0,
            "avg_processing_time_ms": round(stats.avg_processing_ms or 0, 2),
            "avg_first_chunk_time_ms": round(stats.avg_first_chunk_ms or 0, 2),
            "unique_ips": stats.unique_ips or 0,
            "streaming_requests": stats.streaming_requests or 0,
            "full_audio_requests": stats.full_audio_requests or 0,
            "error_count": stats.failed_requests or 0,
            "streaming_count": stats.streaming_requests or 0,
        }

    @staticmethod
    def get_hourly_stats(db: Session, hours: int = 24) -> List[Dict[str, Any]]:
        since = datetime.utcnow() - timedelta(hours=hours)
        results = db.query(
            func.strftime("%Y-%m-%d %H:00:00", RequestLog.created_at).label("hour"),
            func.count(RequestLog.id).label("requests"),
            func.sum(RequestLog.text_length).label("characters"),
            func.avg(RequestLog.processing_time_ms).label("avg_time_ms"),
            func.count(RequestLog.id).filter(RequestLog.is_error == True).label("errors"),
        ).filter(
            RequestLog.created_at >= since
        ).group_by(
            func.strftime("%Y-%m-%d %H:00:00", RequestLog.created_at)
        ).order_by("hour").all()

        return [
            {
                "hour": r.hour,
                "requests": r.requests or 0,
                "characters": r.characters or 0,
                "avg_time_ms": round(r.avg_time_ms or 0, 2),
                "errors": r.errors or 0,
            }
            for r in results
        ]


class VoiceUsageRepository:
    @staticmethod
    def increment(
        db: Session,
        voice_name: str,
        characters: int,
        api_key_id: Optional[int] = None,
    ) -> None:
        today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        usage = db.query(VoiceUsage).filter(
            VoiceUsage.voice_name == voice_name,
            VoiceUsage.date == today,
            VoiceUsage.api_key_id == api_key_id,
        ).first()

        if usage:
            usage.usage_count += 1
            usage.total_characters += characters
        else:
            usage = VoiceUsage(
                voice_name=voice_name,
                api_key_id=api_key_id,
                date=today,
                usage_count=1,
                total_characters=characters,
            )
            db.add(usage)
        db.commit()

    @staticmethod
    def get_popular_voices(db: Session, days: int = 30, limit: int = 10) -> List[Dict[str, Any]]:
        since = datetime.utcnow() - timedelta(days=days)
        results = db.query(
            VoiceUsage.voice_name,
            func.sum(VoiceUsage.usage_count).label("total_usage"),
            func.sum(VoiceUsage.total_characters).label("total_characters"),
        ).filter(VoiceUsage.date >= since).group_by(VoiceUsage.voice_name).order_by(
            func.sum(VoiceUsage.usage_count).desc()
        ).limit(limit).all()

        return [
            {"voice_name": r.voice_name, "total_usage": r.total_usage or 0, "total_characters": r.total_characters or 0}
            for r in results
        ]


class SystemMetricsRepository:
    @staticmethod
    def get_latest(db: Session):
        return db.query(SystemMetrics).order_by(SystemMetrics.timestamp.desc()).first()
