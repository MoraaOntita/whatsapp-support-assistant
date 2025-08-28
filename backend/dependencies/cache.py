import os
import re
import hashlib
import logging
from typing import Any, Optional
import redis.asyncio as redis

logger = logging.getLogger(__name__)

# Redis client (singleton)
redis_client: Optional[redis.Redis] = None

REDIS_URL = os.getenv("REDIS_URL")


async def get_redis() -> redis.Redis:
    """
    Lazily initialize Redis client (singleton).
    """
    global redis_client
    if redis_client is None:
        redis_client = redis.from_url(
            REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
        )
        logger.info(f"Connected to Redis at {REDIS_URL}")
    return redis_client


def normalize_cache_key(query: str, source: str, identifier: str) -> str:
    """
    Normalize query into a consistent, hashed cache key.
    Includes source (web/whatsapp) and identifier (user_id or phone_number).
    """
    normalized = query.strip().lower()
    normalized = re.sub(r"\s+", " ", normalized)       # collapse spaces
    normalized = re.sub(r"[^\w\s]", "", normalized)   # strip punctuation

    hashed_query = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return f"{source}:{identifier}:{hashed_query}"


async def get_cache(key: str) -> Optional[dict]:
    """
    Get cached value for a given key.
    """
    try:
        r = await get_redis()
        value = await r.get(key)
        if value:
            import json
            return json.loads(value)
        return None
    except Exception as e:
        logger.error(f"Cache get failed for key {key}: {e}")
        return None


async def set_cache(key: str, value: dict, ttl: int = 600) -> None:
    """
    Set cache value for a given key with TTL.
    """
    try:
        r = await get_redis()
        import json
        await r.set(key, json.dumps(value), ex=ttl)
    except Exception as e:
        logger.error(f"Cache set failed for key {key}: {e}")
