import os
import logging
import httpx
from fastapi import APIRouter, Request, HTTPException
from dotenv import load_dotenv

# Load .env variables
load_dotenv() 

from ..dependencies.cache import get_cache, set_cache, normalize_cache_key
from ..api.rag import retriever, generator
from ..dependencies.supabase_client import store_chat_history

logger = logging.getLogger(__name__)
router = APIRouter()

# WhatsApp config from environment
WHATSAPP_VERIFY_TOKEN = os.getenv("VERIFY_TOKEN")
WHATSAPP_PHONE_ID = os.getenv("PHONE_NUMBER_ID")
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN")
GRAPH_API_URL = f"https://graph.facebook.com/v13.0/{WHATSAPP_PHONE_ID}/messages"


@router.get("/webhook")
async def verify_webhook(request: Request):
    """
    Webhook verification endpoint required by Meta.
    """
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    if mode == "subscribe" and token == WHATSAPP_VERIFY_TOKEN:
        logger.info("Webhook verified successfully")
        return int(challenge)
    else:
        logger.warning("Webhook verification failed")
        raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/webhook")
async def receive_message(request: Request):
    """
    Receive messages from WhatsApp and respond using RAG.
    """
    try:
        payload = await request.json()
        logger.info(f"Incoming WhatsApp payload: {payload}")

        # Navigate Meta's nested JSON structure
        entry = payload.get("entry", [])
        for e in entry:
            changes = e.get("changes", [])
            for change in changes:
                value = change.get("value", {})
                messages = value.get("messages", [])
                for msg in messages:
                    phone_number = msg["from"]
                    text = msg["text"]["body"]
                    message_id = msg.get("id")  # unique ID from WhatsApp

                    logger.info(f"Received message from {phone_number}: {text} (id={message_id})")

                    # Redis key to track last processed message for this user
                    last_msg_key = f"whatsapp:last_message:{phone_number}"
                    last_message = await get_cache(last_msg_key)

                    if last_message == message_id:
                        logger.info(f"Duplicate message detected for {phone_number}, skipping generation.")
                        continue  # skip duplicate

                    # Build cache key for RAG generation
                    cache_key = normalize_cache_key(text, "whatsapp", phone_number)
                    cached = await get_cache(cache_key)
                    if cached:
                        answer = cached["answer"]
                        matches = cached["matches"]
                        logger.info(f"Cache hit for WhatsApp message from {phone_number}")
                    else:
                        matches = await retriever.retrieve(text)
                        answer = await generator.generate(text, matches)

                        # If generator fails, provide a fallback message
                        if not answer:
                            answer = (
                                "Sorry, LagosMums is experiencing an issue. "
                                "Please contact customer support at +1 555 189 0655."
                            )

                        await set_cache(cache_key, {"answer": answer, "matches": matches}, ttl=600)

                    # Store chat history
                    await store_chat_history(
                        user_id=None,
                        phone_number=phone_number,
                        query=text,
                        answer=answer,
                        source="whatsapp"
                    )

                    # Send response back to WhatsApp
                    async with httpx.AsyncClient() as client:
                        await client.post(
                            GRAPH_API_URL,
                            headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
                            json={
                                "messaging_product": "whatsapp",
                                "to": phone_number,
                                "text": {"body": answer}
                            }
                        )

                    # Mark this message as processed in Redis (short TTL)
                    await set_cache(last_msg_key, message_id, ttl=300)

        return {"status": "ok"}

    except Exception as e:
        logger.exception(f"Error handling WhatsApp message: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")
