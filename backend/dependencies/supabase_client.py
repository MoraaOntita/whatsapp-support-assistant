# backend/dependencies/supabase_client.py
import os
import requests
from datetime import datetime

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

def store_chat_history(user_id: str, query: str, answer: str):
    """Stores a chat entry in Supabase via REST API."""
    url = f"{SUPABASE_URL}/rest/v1/chat_history"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "user_id": user_id,
        "query": query,
        "answer": answer,
        "created_at": datetime.utcnow().isoformat()
    }

    res = requests.post(url, headers=headers, json=payload)
    if res.status_code not in (200, 201):
        raise RuntimeError(f"Failed to store chat history: {res.text}")
