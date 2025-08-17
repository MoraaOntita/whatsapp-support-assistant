import os
import json
import redis.asyncio as redis
import logging

logger = logging.getLogger(__name__)

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

redis_client = redis.from_url(REDIS_URL, decode_responses=True)

async def set_cache(key: str, value: dict, ttl: int = 600):
    try:
        await redis_client.set(key, json.dumps(value), ex=ttl)
    except Exception as e:
        logger.error(f"Failed to set cache for {key}: {e}")

async def get_cache(key: str) -> dict | None:
    try:
        data = await redis_client.get(key)
        return json.loads(data) if data else None
    except Exception as e:
        logger.error(f"Failed to get cache for {key}: {e}")
        return None
