import os
import logging
from datetime import datetime
from fastapi import Request, HTTPException
from typing import Optional
import httpx

logger = logging.getLogger(__name__)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")  # For server-side operations like inserting chat history

# -------------------------
# Chat history helper
# -------------------------
async def store_chat_history(user_id: str | None, query: str, answer: str, source: str, phone_number: str | None = None):
    """
    Store a query & answer pair in the Supabase chat_history table.
    """
    payload = {
        "user_id": user_id,
        "phone_number": phone_number,
        "query": query,
        "answer": answer,
        "source": source,
        "created_at": datetime.utcnow().isoformat()
    }

    async with httpx.AsyncClient(timeout=10) as client:
        res = await client.post(
            f"{SUPABASE_URL}/rest/v1/chat_history",
            headers={
                "Authorization": f"Bearer {SUPABASE_SERVICE_KEY}",
                "apikey": SUPABASE_SERVICE_KEY,
                "Content-Type": "application/json",
                "Prefer": "return=representation",
            },
            json=payload,
        )

    if res.status_code not in (200, 201):
        logger.error(f"Failed to store chat history: {res.text}")