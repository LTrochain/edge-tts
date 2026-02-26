"""
Rate limiting middleware and utilities.
"""

from datetime import datetime, timedelta
from typing import Dict, Tuple
from collections import defaultdict
import threading
import time

from fastapi import HTTPException
from sqlalchemy.orm import Session

from api.database.models import APIKey


class RateLimiter:
    """
    In-memory rate limiter using sliding window algorithm.
    """

    def __init__(self):
        self._requests: Dict[int, list] = defaultdict(list)
        self._lock = threading.Lock()
        self._last_cleanup = time.time()
        self._cleanup_interval = 60

    def _cleanup_old_entries(self):
        now = time.time()
        if now - self._last_cleanup < self._cleanup_interval:
            return

        max_window = 3600
        cutoff = now - max_window

        with self._lock:
            for key_id in list(self._requests.keys()):
                self._requests[key_id] = [
                    (ts, count) for ts, count in self._requests[key_id]
                    if ts > cutoff
                ]
                if not self._requests[key_id]:
                    del self._requests[key_id]
            self._last_cleanup = now

    def check(self, api_key_id: int, rate_limit: int, rate_window: int) -> Tuple[bool, int, int]:
        self._cleanup_old_entries()

        now = time.time()
        window_start = now - rate_window

        with self._lock:
            requests = self._requests[api_key_id]
            requests_in_window = sum(
                count for ts, count in requests
                if ts > window_start
            )

            if requests_in_window >= rate_limit:
                oldest_in_window = min(
                    (ts for ts, _ in requests if ts > window_start),
                    default=now
                )
                reset_time = int(oldest_in_window + rate_window - now)
                return False, 0, reset_time

            self._requests[api_key_id].append((now, 1))
            remaining = rate_limit - requests_in_window - 1
            reset_time = rate_window

            return True, remaining, reset_time

    def reset(self, api_key_id: int):
        with self._lock:
            self._requests.pop(api_key_id, None)


_rate_limiter = RateLimiter()


def get_rate_limiter() -> RateLimiter:
    return _rate_limiter


def check_rate_limit(db: Session, api_key: APIKey) -> None:
    limiter = get_rate_limiter()

    allowed, remaining, reset_time = limiter.check(
        api_key.id,
        api_key.rate_limit,
        api_key.rate_window
    )

    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded. Try again in {reset_time} seconds.",
            headers={
                "X-RateLimit-Limit": str(api_key.rate_limit),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(reset_time),
                "Retry-After": str(reset_time)
            }
        )
