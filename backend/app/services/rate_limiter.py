"""
Rate Limiter — Token Bucket Algorithm
Assignment requirement: Implement a rate-limiter on the Ingestion API
to prevent cascading failures.
Default: 10,000 tokens/sec global, 1,000/sec per IP.
"""

import time
import asyncio
import logging
from typing import Dict
from dataclasses import dataclass, field
from fastapi import HTTPException, Request

logger = logging.getLogger(__name__)


@dataclass
class TokenBucket:
    capacity:    float
    refill_rate: float
    tokens:      float = field(init=False)
    last_refill: float = field(init=False)
    _lock:       asyncio.Lock = field(init=False, repr=False)

    def __post_init__(self):
        self.tokens      = self.capacity
        self.last_refill = time.monotonic()
        self._lock       = asyncio.Lock()

    async def consume(self, tokens: int = 1) -> bool:
        async with self._lock:
            now     = time.monotonic()
            elapsed = now - self.last_refill
            self.tokens      = min(self.capacity, self.tokens + elapsed * self.refill_rate)
            self.last_refill = now
            if self.tokens >= tokens:
                self.tokens -= tokens
                return True
            return False


class RateLimiter:
    def __init__(
        self,
        global_capacity:    float = 10_000,
        global_refill_rate: float = 10_000,
        per_ip_capacity:    float = 1_000,
        per_ip_refill_rate: float = 1_000,
    ):
        self._global_bucket = TokenBucket(
            capacity=global_capacity,
            refill_rate=global_refill_rate,
        )
        self._ip_buckets: Dict[str, TokenBucket] = {}
        self._per_ip_capacity    = per_ip_capacity
        self._per_ip_refill_rate = per_ip_refill_rate

    def _get_ip_bucket(self, client_ip: str) -> TokenBucket:
        if client_ip not in self._ip_buckets:
            self._ip_buckets[client_ip] = TokenBucket(
                capacity=self._per_ip_capacity,
                refill_rate=self._per_ip_refill_rate,
            )
        return self._ip_buckets[client_ip]

    async def check(self, request: Request):
        client_ip = request.client.host if request.client else "unknown"
        global_ok = await self._global_bucket.consume(1)
        if not global_ok:
            logger.warning(f"[RATE LIMIT] Global limit exceeded from {client_ip}")
            raise HTTPException(
                status_code=429,
                detail={
                    "error": "rate_limit_exceeded",
                    "message": "Global ingestion rate limit exceeded. Retry after 1 second.",
                    "retry_after": 1,
                }
            )
        ip_bucket = self._get_ip_bucket(client_ip)
        ip_ok     = await ip_bucket.consume(1)
        if not ip_ok:
            logger.warning(f"[RATE LIMIT] Per-IP limit exceeded for {client_ip}")
            raise HTTPException(
                status_code=429,
                detail={
                    "error": "rate_limit_exceeded",
                    "message": f"Per-IP rate limit exceeded. Retry after 1 second.",
                    "retry_after": 1,
                }
            )


rate_limiter = RateLimiter()