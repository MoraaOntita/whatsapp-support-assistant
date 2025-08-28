import os
import httpx
import logging
from fastapi import Request, HTTPException
from typing import Optional

logger = logging.getLogger(__name__)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY")


async def _validate_token(token: str) -> dict:
    """Helper to validate a Supabase JWT token and return user info."""
    async with httpx.AsyncClient(timeout=10) as client:
        res = await client.get(
            f"{SUPABASE_URL}/auth/v1/user",
            headers={
                "Authorization": f"Bearer {token}",
                "apikey": SUPABASE_ANON_KEY,
            },
        )
    if res.status_code != 200:
        raise HTTPException(status_code=401, detail="Invalid token")
    return res.json()


async def get_current_user(request: Request) -> dict:
    """Strict mode – require valid token, used for web requests."""
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid token")

    token = auth_header.split(" ")[1]
    return await _validate_token(token)


async def get_current_user_optional(request: Request) -> Optional[dict]:
    """Optional mode – allow missing token (used for WhatsApp)."""
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        return None

    token = auth_header.split(" ")[1]
    return await _validate_token(token)
