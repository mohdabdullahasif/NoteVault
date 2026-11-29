"""Sliding-window rate limiter with Redis backend and in-memory fallback."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Any

from fastapi import status

from notevault.errors import AppError


class RateLimiter:
    """Sliding-window rate limiter supporting Redis or in-memory storage."""

    def __init__(self, redis_url: str = "") -> None:
        self._memory: dict[str, deque[float]] = defaultdict(deque)
        self._redis: Any = None
        if redis_url:
            try:
                import redis

                client = redis.Redis.from_url(redis_url, decode_responses=True)
                client.ping()
                self._redis = client
            except (ImportError, OSError):
                self._redis = None

    def clear(self) -> None:
        self._memory.clear()

    def check(self, key: str, limit: int, window_seconds: int) -> None:
        """Enforce *limit* requests per *window_seconds* for *key*; raise 429 on exceed."""
        if limit <= 0:
            return
        now = time.time()
        if self._redis is not None:
            try:
                self._check_redis(key, limit, window_seconds, now)
                return
            except AppError:
                raise
            except OSError:
                self._redis = None
        self._check_memory(key, limit, window_seconds, now)

    def _check_memory(self, key: str, limit: int, window_seconds: int, now: float) -> None:
        bucket = self._memory[key]
        cutoff = now - window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(window_seconds - (now - bucket[0])) + 1)
            raise AppError(
                code="rate_limited",
                message="Too many requests. Please slow down.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(retry_after)},
            )
        bucket.append(now)

    def _check_redis(self, key: str, limit: int, window_seconds: int, now: float) -> None:
        rkey = f"rl:{key}"
        cutoff = now - window_seconds
        pipe = self._redis.pipeline()
        pipe.zremrangebyscore(rkey, 0, cutoff)
        pipe.zcard(rkey)
        pipe.zadd(rkey, {f"{now}:{limit}": now})
        pipe.expire(rkey, window_seconds)
        _, count, _, _ = pipe.execute()
        if int(count) >= limit:
            raise AppError(
                code="rate_limited",
                message="Too many requests. Please slow down.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(window_seconds)},
            )
