"""In-memory sliding-window rate limiter for auth endpoints.

Note: Suitable for single-process local/dev deployments. Multi-worker production
deployments should enforce rate limits in Redis or a reverse proxy.
"""

from __future__ import annotations

from collections import defaultdict, deque
import time
from fastapi import HTTPException, Request


class RateLimiter:
    def __init__(self, max_calls: int, window_seconds: int) -> None:
        self.max_calls = max_calls
        self.window = window_seconds
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.max_calls:
            retry = int(self.window - (now - q[0])) + 1
            raise HTTPException(
                status_code=429,
                detail="Too many attempts. Try again later.",
                headers={"Retry-After": str(retry)},
            )
        q.append(now)

    def reset(self) -> None:
        self.hits.clear()


login_limiter = RateLimiter(max_calls=8, window_seconds=60)
login_ip_limiter = RateLimiter(max_calls=30, window_seconds=60)
register_limiter = RateLimiter(max_calls=5, window_seconds=300)
register_ip_limiter = RateLimiter(max_calls=15, window_seconds=300)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def client_key(request: Request, email: str = "") -> str:
    return f"{client_ip(request)}|{email.lower()}"
