"""Simple per-IP rate limits for sensitive endpoints (sign-in, sign-up, codes, resets, chat).

    @router.post("/login", dependencies=[rate_limit("login", 20, 300)])

Counts are kept in memory in the API process, which is right for one server. If Vaultify
ever runs several API instances, the counts must move to a shared store such as Redis.
"""

import math
import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request, status

from app.core.config import get_settings

_hits: dict[tuple[str, str], deque] = defaultdict(deque)
_lock = threading.Lock()


def reset() -> None:
    """Forget every count (used by tests)."""
    with _lock:
        _hits.clear()


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def check(bucket: str, key: str, max_calls: int, window_seconds: int) -> None:
    """Raise 429 if `key` already made `max_calls` calls to `bucket` within the window."""
    if not get_settings().rate_limit_enabled:
        return
    now = time.monotonic()
    with _lock:
        calls = _hits[(bucket, key)]
        while calls and now - calls[0] >= window_seconds:
            calls.popleft()
        if len(calls) >= max_calls:
            retry_after = math.ceil(window_seconds - (now - calls[0]))
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Too many requests. Please wait a few minutes and try again.",
                headers={"Retry-After": str(max(retry_after, 1))},
            )
        calls.append(now)


def rate_limit(bucket: str, max_calls: int, window_seconds: int):
    """A FastAPI dependency: at most `max_calls` per client IP per `window_seconds`."""

    def dependency(request: Request) -> None:
        check(bucket, _client_ip(request), max_calls, window_seconds)

    return Depends(dependency)
