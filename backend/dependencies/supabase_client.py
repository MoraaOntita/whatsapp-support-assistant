import os
import logging
from datetime import datetime
from typing import Optional
import httpx
from supabase import create_client, Client 

logger = logging.getLogger(__name__)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

#Create a global client instance
supabase: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)

async def store_chat_history(
    user_id: Optional[str],
    query: str,
    answer: str,
    source: str,
    phone_number: Optional[str] = None
):
    """
    Store a query & answer pair in the Supabase chat_history table.
    """
    if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
        logger.error("Supabase URL or service key not set")
        return

    payload = {
        "user_id": user_id or f"wa:{phone_number}",
        "phone_number": phone_number,
        "query": query,
        "answer": answer,
        "source": source,
        "created_at": datetime.utcnow().isoformat()
    }

    async with httpx.AsyncClient(timeout=10) as client:
        try:
            res = await client.post(
                f"{SUPABASE_URL}/rest/v1/chat_history",
                headers={
                    "apikey": SUPABASE_SERVICE_KEY,
                    "Authorization": f"Bearer {SUPABASE_SERVICE_KEY}",
                    "Content-Type": "application/json",
                    "Prefer": "return=representation",
                },
                json=payload,
            )

            if res.status_code not in (200, 201):
                logger.error(f"Failed to store chat history ({res.status_code}): {res.text}")
            else:
                logger.debug(f"Chat stored successfully: {payload}")

        except httpx.HTTPError as e:
            logger.exception(f"HTTP error while storing chat history: {e}")
