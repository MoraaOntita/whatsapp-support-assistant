import os
import re
import hashlib
import json
import logging
from typing import Any, Optional, Union, List
import redis.asyncio as redis

# only needed if you want to cache LangChain Documents
try:
    from langchain.schema import Document
    LANGCHAIN_AVAILABLE = True
except ImportError:
    LANGCHAIN_AVAILABLE = False

logger = logging.getLogger(__name__)

# Redis URL
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

# Singleton Redis client
redis_client: Optional[redis.Redis] = None


async def get_redis() -> redis.Redis:
    """
    Lazily initialize Redis client (singleton).
    """
    global redis_client
    if redis_client is None:
        try:
            redis_client = redis.from_url(
                REDIS_URL,
                encoding="utf-8",
                decode_responses=True,
            )
            # Test connection
            await redis_client.ping()
            logger.info(f"Connected to Redis at {REDIS_URL}")
        except Exception as e:
            logger.error(f"Redis connection failed: {e}")
            raise
    return redis_client


def normalize_cache_key(query: str, source: str, identifier: str) -> str:
    """
    Normalize query into a consistent, hashed cache key.
    Includes source (web/whatsapp) and identifier (user_id or phone_number).
    """
    normalized = query.strip().lower()
    normalized = re.sub(r"\s+", " ", normalized)       # collapse spaces
    normalized = re.sub(r"[^\w\s]", "", normalized)   # remove punctuation
    hashed_query = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return f"{source}:{identifier}:{hashed_query}"


async def get_cache(key: str) -> Optional[Union[dict, List["Document"]]]:
    """
    Get cached value for a given key.
    Returns dict or list of Documents if stored.
    """
    try:
        r = await get_redis()
        value = await r.get(key)
        if not value:
            return None

        data = json.loads(value)

        # Convert back to Document objects if applicable
        if LANGCHAIN_AVAILABLE and isinstance(data, list):
            documents = []
            for item in data:
                if isinstance(item, dict) and "page_content" in item:
                    page_content = item.get("page_content", "") or ""
                    metadata = item.get("metadata", {}) if isinstance(item.get("metadata", {}), dict) else {}
                    documents.append(Document(page_content=page_content, metadata=metadata))
                else:
                    documents.append(item)
            return documents

        return data

    except Exception as e:
        logger.error(f"Cache GET failed for key {key}: {e}")
        return None


async def set_cache(key: str, value: Any, ttl: int = 600) -> None:
    """
    Safely set cache in Redis with JSON serialization.
    Handles:
      - dicts
      - strings
      - ints, floats, bool, None
      - single Document or list of Documents
      - mixed lists
    Converts any non-serializable object to string.
    """
    try:
        r = await get_redis()

        def serialize_item(item: Any) -> Any:
            # Document-like objects
            if hasattr(item, "page_content") and hasattr(item, "metadata"):
                return {
                    "page_content": getattr(item, "page_content", "") or "",
                    "metadata": getattr(item, "metadata", {}) or {}
                }
            # Basic JSON types
            elif isinstance(item, (dict, list, str, int, float, bool, type(None))):
                # recursively serialize lists/dicts
                if isinstance(item, list):
                    return [serialize_item(i) for i in item]
                elif isinstance(item, dict):
                    return {k: serialize_item(v) for k, v in item.items()}
                return item
            # fallback
            else:
                logger.warning(f"Converting non-serializable item to string: {item}")
                return str(item)

        value_to_store = serialize_item(value)

        json_value = json.dumps(value_to_store)
        await r.set(key, json_value, ex=ttl)
        logger.debug(f"Cache SET success for key {key}")

    except Exception as e:
        logger.error(f"Cache SET failed for key {key}: {e}")



