import os
import logging
from fastapi import Request, HTTPException
from jose import JWTError, jwt

from .supabase_client import supabase

logger = logging.getLogger(__name__)

SECRET_KEY = os.getenv("JWT_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY environment variable not set")
ALGORITHM = "HS256"


async def get_current_user(request: Request) -> dict:
    """Require a valid JWT from either Authorization header or cookie."""
    token = None

    # 1. Check Authorization header
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1]

    # 2. If no header, try cookie
    if not token:
        token = request.cookies.get("access_token")

    if not token:
        raise HTTPException(status_code=401, detail="Missing or invalid token")

    try:
        # Decode JWT
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token payload")

        # Fetch user from Supabase including personalization fields (new)
        res = supabase.table("users").select("id, email, full_name, children_info").eq("id", user_id).execute()
        if not res.data:
            raise HTTPException(status_code=401, detail="User not found")

        return res.data[0]  # new fields are now available in user dict

    except JWTError as e:
        logger.error(f"JWT decode error: {e}")
        raise HTTPException(status_code=401, detail="Token is invalid or expired")
