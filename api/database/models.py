"""
Database models for API Manager.
"""

from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, DateTime,
    Boolean, Text, ForeignKey, create_engine, Index,
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, sessionmaker

Base = declarative_base()


class APIKey(Base):
    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True)
    rate_limit = Column(Integer, default=100)
    rate_window = Column(Integer, default=60)

    sessions = relationship("Session", back_populates="api_key", cascade="all, delete-orphan")
    requests = relationship("RequestLog", back_populates="api_key", cascade="all, delete-orphan")


class Session(Base):
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(64), unique=True, nullable=False, index=True)
    api_key_id = Column(Integer, ForeignKey("api_keys.id"), nullable=True)
    client_ip = Column(String(45), nullable=True)
    user_agent = Column(String(512), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_activity = Column(DateTime, default=datetime.utcnow)
    is_active = Column(Boolean, default=True)

    api_key = relationship("APIKey", back_populates="sessions")
    requests = relationship("RequestLog", back_populates="session", cascade="all, delete-orphan")


class RequestLog(Base):
    __tablename__ = "request_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    request_id = Column(String(64), unique=True, nullable=False, index=True)
    api_key_id = Column(Integer, ForeignKey("api_keys.id"), nullable=True)
    session_id = Column(Integer, ForeignKey("sessions.id"), nullable=True)

    endpoint = Column(String(255), nullable=False)
    method = Column(String(10), nullable=False)
    client_ip = Column(String(45), nullable=True)
    user_agent = Column(String(512), nullable=True)

    text_input = Column(Text, nullable=True)
    text_length = Column(Integer, nullable=True)
    voice_used = Column(String(255), nullable=True)
    is_streaming = Column(Boolean, default=False)

    status_code = Column(Integer, nullable=True)
    audio_duration_ms = Column(Integer, nullable=True)
    audio_size_bytes = Column(Integer, nullable=True)

    processing_time_ms = Column(Float, nullable=True)
    first_chunk_time_ms = Column(Float, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    completed_at = Column(DateTime, nullable=True)

    error_message = Column(Text, nullable=True)
    is_error = Column(Boolean, default=False)

    api_key = relationship("APIKey", back_populates="requests")
    session = relationship("Session", back_populates="requests")

    __table_args__ = (
        Index("idx_created_at_api_key", "created_at", "api_key_id"),
        Index("idx_endpoint_method", "endpoint", "method"),
    )


class UsageStats(Base):
    __tablename__ = "usage_stats"

    id = Column(Integer, primary_key=True, autoincrement=True)
    api_key_id = Column(Integer, ForeignKey("api_keys.id"), nullable=True)
    period_type = Column(String(20), nullable=False)
    period_start = Column(DateTime, nullable=False, index=True)
    period_end = Column(DateTime, nullable=False)

    total_requests = Column(Integer, default=0)
    successful_requests = Column(Integer, default=0)
    failed_requests = Column(Integer, default=0)
    total_characters = Column(Integer, default=0)
    total_audio_duration_ms = Column(Integer, default=0)
    total_audio_size_bytes = Column(Integer, default=0)
    avg_processing_time_ms = Column(Float, default=0.0)
    avg_first_chunk_time_ms = Column(Float, default=0.0)
    unique_sessions = Column(Integer, default=0)
    unique_ips = Column(Integer, default=0)

    __table_args__ = (
        Index("idx_period_api_key", "period_type", "period_start", "api_key_id"),
    )


class VoiceUsage(Base):
    __tablename__ = "voice_usage"

    id = Column(Integer, primary_key=True, autoincrement=True)
    voice_name = Column(String(255), nullable=False, index=True)
    api_key_id = Column(Integer, ForeignKey("api_keys.id"), nullable=True)
    date = Column(DateTime, nullable=False, index=True)
    usage_count = Column(Integer, default=0)
    total_characters = Column(Integer, default=0)

    __table_args__ = (Index("idx_voice_date", "voice_name", "date"),)


class SystemMetrics(Base):
    __tablename__ = "system_metrics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    cpu_percent = Column(Float, nullable=True)
    memory_percent = Column(Float, nullable=True)
    memory_used_mb = Column(Float, nullable=True)
    active_connections = Column(Integer, default=0)
    requests_per_second = Column(Float, default=0.0)
    avg_response_time_ms = Column(Float, default=0.0)
    pending_requests = Column(Integer, default=0)


def init_database(database_url: str):
    engine = create_engine(database_url, echo=False)
    Base.metadata.create_all(engine)
    return engine


def get_session_maker(engine):
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)
