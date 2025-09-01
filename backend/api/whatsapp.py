import os
import re
import httpx
import logging
import tempfile
import subprocess
from io import BytesIO
from openai import OpenAI
from fastapi import APIRouter, Request, HTTPException, BackgroundTasks
from dotenv import load_dotenv

# Load .env variables
load_dotenv() 

import asyncio
from concurrent.futures import ThreadPoolExecutor

from ..dependencies.cache import get_cache, set_cache, normalize_cache_key
from ..api.rag import retriever, generator
from ..dependencies.supabase_client import store_chat_history
from ..api.onboarding import handle_onboarding 
from ..utils.personalization import build_personalized_context, format_greeting

logger = logging.getLogger(__name__)
router = APIRouter()
executor = ThreadPoolExecutor()

# WhatsApp config from environment
WHATSAPP_VERIFY_TOKEN = os.getenv("VERIFY_TOKEN")
WHATSAPP_PHONE_ID = os.getenv("PHONE_NUMBER_ID")
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN")
GRAPH_API_URL = f"https://graph.facebook.com/v13.0/{WHATSAPP_PHONE_ID}/messages"

#Supabase config (used to check if a user is registered)
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")


async def get_user_profile(phone_number: str) -> dict:
    """
    Fetch full user profile from Supabase by phone number.
    """
    try:
        params = {
            "select": "*",
            "phone_number": f"eq.{phone_number}",
            "limit": "1",
        }
        headers = {
            "apikey": SUPABASE_SERVICE_KEY,
            "Authorization": f"Bearer {SUPABASE_SERVICE_KEY}",
        }
        async with httpx.AsyncClient(timeout=10) as client:
            res = await client.get(f"{SUPABASE_URL}/rest/v1/users", params=params, headers=headers)

        if res.status_code != 200:
            logger.error(f"Supabase profile query failed ({res.status_code}): {res.text}")
            return {}

        rows = res.json()
        return rows[0] if rows else {}

    except Exception as e:
        logger.exception(f"Error fetching user profile: {e}")
        return {}

async def send_whatsapp_text(to_phone: str, body: str) -> None:
    """
    Small helper to send a text message back to WhatsApp.
    """
    async with httpx.AsyncClient(timeout=15) as client:
        await client.post(
            GRAPH_API_URL,
            headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
            json={
                "messaging_product": "whatsapp",
                "to": to_phone,
                "text": {"body": body},
            },
        )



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
async def receive_message(request: Request, background_tasks: BackgroundTasks):
    """
    Receive messages from WhatsApp and respond using RAG.
    """
    try:
        payload = await request.json()
        logger.debug(f"Incoming WhatsApp payload: {payload}")

        # Kick off background task, don't block webhook response
        background_tasks.add_task(process_incoming_message, payload)

        # Respond right away so WhatsApp doesn’t retry
        return {"status": "ack"}

    except Exception as e:
        logger.exception(f"Error receiving WhatsApp message: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


async def process_incoming_message(payload: dict):
        """
        Handle incoming WhatsApp message asynchronously.
        """
        try:
            # Navigate Meta's nested JSON structure
            entry = payload.get("entry", [])
            for e in entry:
                changes = e.get("changes", [])
                for change in changes:
                    value = change.get("value", {})
                    # Only handle new incoming messages
                    if "messages" not in value:
                        logger.debug("Non-message event received (status update), ignoring.")
                        continue


                    messages = value.get("messages", [])
                    for msg in messages:
                        phone_number = msg["from"]
                        message_id = msg.get("id")
                        msg_type = msg.get("type")

                        if msg_type == "text" and "text" in msg:
                            text = msg["text"]["body"]
                        elif msg_type == "audio" and "audio" in msg:
                            audio_id = msg["audio"]["id"]
                            text = await transcribe_audio_message(audio_id)
                            if not text.strip():
                                await send_whatsapp_text(phone_number, 
                                    "Sorry, I couldn't understand your audio. Please type your message instead."
                                )
                                await set_cache(f"whatsapp:last_message:{phone_number}", message_id, ttl=300)
                                continue
                        else:
                            logger.info(f"Ignoring unsupported message type from {phone_number}: {msg_type}")
                            continue

                        logger.info(f"Received message from {phone_number}: {text} (id={message_id})")


                        # Deduplicate with Redis
                        last_msg_key = f"whatsapp:last_message:{phone_number}"
                        last_message = await get_cache(last_msg_key)

                        if last_message == message_id:
                            logger.info(f"Duplicate message detected for {phone_number}, skipping generation.")
                            continue


                        # Onboarding gate
                        user_profile = await get_user_profile(phone_number)

                        if not user_profile or not user_profile.get("registered"):
                            reply = await handle_onboarding(phone_number, text)
                            await send_whatsapp_text(phone_number, reply)
                            await set_cache(last_msg_key, message_id, ttl=300)
                            continue

                        # Greeting vs RAG
                        if text.lower() in ["hi", "hello", "hey"]:
                            answer = await format_greeting(user_profile)
                        else:
                            # First check cache
                            cache_key = normalize_cache_key(text, "whatsapp", phone_number)
                            cached = await get_cache(cache_key)

                            if cached:
                                answer = cached["answer"]
                                matches = cached["matches"]
                                logger.info(f"Cache hit for WhatsApp message from {phone_number}")
                            else:
                                # Personalized RAG flow
                                system_context = await build_personalized_context(user_profile, text)
                                matches = await retriever.retrieve(system_context)
                                answer = await generator.generate(system_context, matches)

                                if not answer:
                                    answer = (
                                        "Sorry, LagosMums is experiencing an issue. "
                                        "Please contact customer support at +1 555 189 0655."
                                    )

                                await set_cache(cache_key, {"answer": answer, "matches": matches}, ttl=600)

                        # Convert Markdown to WhatsApp-friendly formatting
                        def markdown_to_whatsapp(md_text: str) -> str:
                            
                            # Convert headings (# or ##) to bold
                            md_text = re.sub(r"^#{1,6}\s*(.+)$", r"*\1*", md_text, flags=re.MULTILINE)

                            # Convert unordered lists (-, *, +) to bullet points
                            md_text = re.sub(r"^\s*[-*+]\s+", "• ", md_text, flags=re.MULTILINE)

                            # Convert numbered lists (1., 2., etc.) → keep numbers
                            md_text = re.sub(r"^\s*(\d+)\.\s+", r"\1. ", md_text, flags=re.MULTILINE)

                            # Convert bold/italic syntax: **bold** → *bold*, _italic_ → _italic_
                            md_text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", md_text)
                            md_text = re.sub(r"__(.+?)__", r"_\1_", md_text)

                            # Remove inline code backticks
                            md_text = md_text.replace("`", "")

                            # Collapse multiple blank lines
                            md_text = re.sub(r"\n{3,}", "\n\n", md_text)

                            # Strip leading/trailing whitespace
                            return md_text.strip()

                        whatsapp_answer = markdown_to_whatsapp(answer)

                        # Store chat history
                        await store_chat_history(
                            user_id=None,
                            phone_number=phone_number,
                            query=text,
                            answer=whatsapp_answer,
                            source="whatsapp"
                        )

                        # Send reply
                        await send_whatsapp_text(phone_number, whatsapp_answer)

                        # Mark processed
                        await set_cache(last_msg_key, message_id, ttl=300)

        except Exception as e:
            logger.exception(f"Background processing failed: {e}")

async def transcribe_audio_message(audio_id: str) -> str:
    try:
        access_token = os.getenv("ACCESS_TOKEN")
        openai_api_key = os.getenv("OPENAI_API_KEY")
        client = OpenAI(api_key=openai_api_key)

        async with httpx.AsyncClient(timeout=30) as http_client:
            # Get media URL
            res = await http_client.get(
                f"https://graph.facebook.com/v13.0/{audio_id}",
                params={"access_token": access_token},
            )
            res.raise_for_status()
            media_url = res.json()["url"]

            # Download audio bytes
            audio_res = await http_client.get(media_url, headers={"Authorization": f"Bearer {access_token}"})
            audio_res.raise_for_status()
            audio_bytes = audio_res.content

        # Convert OGG/Opus → WAV in thread
        def convert_ogg_to_wav(audio_bytes: bytes) -> BytesIO:
            input_file = BytesIO(audio_bytes)
            input_file.name = "audio.ogg"
            output_file = BytesIO()
            output_file.name = "audio.wav"

            process = subprocess.run(
                ["ffmpeg", "-i", "pipe:0", "-ar", "16000", "-ac", "1", "-f", "wav", "pipe:1"],
                input=input_file.read(),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

            if process.returncode != 0:
                raise RuntimeError(f"ffmpeg failed: {process.stderr.decode()}")

            output_file.write(process.stdout)
            output_file.seek(0)
            return output_file

        wav_file = await asyncio.to_thread(convert_ogg_to_wav, audio_bytes)

        # Transcribe in thread
        transcription = await asyncio.to_thread(
            client.audio.transcriptions.create,
            model="whisper-1",
            file=wav_file,
            language="en"
        )

        return transcription.text

    except Exception as e:
        logger.exception(f"Audio transcription failed: {e}")
        return ""
