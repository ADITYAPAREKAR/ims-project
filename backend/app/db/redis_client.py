"""
Redis Connection — redis-py async
1. Hot-Path Cache: dashboard state
2. Debounce State: component_id → work_item_id with 10s TTL
"""

import os
import time
import json
from typing import Optional
import redis.asyncio as aioredis

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379")

KEY_DEBOUNCE   = "debounce:"
KEY_DASHBOARD  = "dashboard"
KEY_THROUGHPUT = "throughput:"

DEBOUNCE_TTL_SECONDS  = 10
DASHBOARD_TTL_SECONDS = 5

_redis: Optional[aioredis.Redis] = None


def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        _redis = aioredis.from_url(
            REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
            max_connections=20,
        )
    return _redis


async def get_debounce_work_item(component_id: str) -> Optional[str]:
    r = get_redis()
    return await r.get(f"{KEY_DEBOUNCE}{component_id}")


async def set_debounce_work_item(component_id: str, work_item_id: str):
    r = get_redis()
    await r.setex(f"{KEY_DEBOUNCE}{component_id}", DEBOUNCE_TTL_SECONDS, work_item_id)


async def get_dashboard_cache() -> Optional[dict]:
    r = get_redis()
    raw = await r.get(KEY_DASHBOARD)
    if raw:
        return json.loads(raw)
    return None


async def set_dashboard_cache(data: dict):
    r = get_redis()
    await r.setex(KEY_DASHBOARD, DASHBOARD_TTL_SECONDS, json.dumps(data, default=str))


async def invalidate_dashboard_cache():
    r = get_redis()
    await r.delete(KEY_DASHBOARD)


async def increment_signal_counter():
    r = get_redis()
    key = f"{KEY_THROUGHPUT}signals"
    await r.incr(key)
    await r.expire(key, 10)


async def get_signal_throughput() -> float:
    r = get_redis()
    key = f"{KEY_THROUGHPUT}signals"
    count = await r.get(key)
    return round(int(count or 0) / 10.0, 2)


async def check_redis() -> dict:
    try:
        start = time.monotonic()
        r = get_redis()
        await r.ping()
        latency = round((time.monotonic() - start) * 1000, 2)
        return {"status": "ok", "latency": latency}
    except Exception:
        return {"status": "error", "latency": None}


async def close_redis():
    global _redis
    if _redis:
        await _redis.aclose()
        _redis = None