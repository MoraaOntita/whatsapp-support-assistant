import os
import re
import httpx
import emoji
import random
import regex
import logging
import subprocess
from io import BytesIO
from openai import OpenAI
from fastapi import APIRouter, Request, HTTPException, BackgroundTasks
from dotenv import load_dotenv
import asyncio
from concurrent.futures import ThreadPoolExecutor
from ..dependencies.cache import get_cache, set_cache, normalize_cache_key
from ..api.rag import retriever, generator
from ..dependencies.supabase_client import store_chat_history
from ..api.onboarding import handle_onboarding
from ..utils.personalization import build_personalized_context, format_greeting
from ai_layer.rag.generation.prompts import build_messages
from fastapi.responses import PlainTextResponse

logger = logging.getLogger(__name__)
router = APIRouter()
executor = ThreadPoolExecutor()

# WhatsApp config
WHATSAPP_VERIFY_TOKEN = os.getenv("VERIFY_TOKEN")
WHATSAPP_PHONE_ID = os.getenv("PHONE_NUMBER_ID")
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN")
GRAPH_API_URL = f"https://graph.facebook.com/v13.0/{WHATSAPP_PHONE_ID}/messages"

# Supabase config
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

# -------------------- Helpers --------------------
async def get_user_profile(phone_number: str) -> dict:
    try:
        params = {"select": "*", "phone_number": f"eq.{phone_number}", "limit": "1"}
        headers = {
            "apikey": SUPABASE_SERVICE_KEY,
            "Authorization": f"Bearer {SUPABASE_SERVICE_KEY}"
        }
        async with httpx.AsyncClient(timeout=10) as client:
            res = await client.get(f"{SUPABASE_URL}/rest/v1/users", params=params, headers=headers)
            if res.status_code != 200:
                logger.error(f"Supabase query failed ({res.status_code}): {res.text}")
                return {}
            rows = res.json()
            return rows[0] if rows else {}
    except Exception as e:
        logger.exception(f"Error fetching user profile: {e}")
        return {}

async def send_whatsapp_text(to_phone: str, body: str) -> None:
    if not body or not body.strip():
        body = "Sorry, something went wrong. Please try again."
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone,
        "text": {"body": body}
    }
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            GRAPH_API_URL,
            headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
            json=payload
        )
        if resp.status_code != 200:
            logger.error(f"WhatsApp send failed [{resp.status_code}]: {resp.text}")
        else:
            logger.info(f"WhatsApp message sent to {to_phone}: {payload}")
            logger.debug(f"WhatsApp response: {resp.text}")

def is_emoji_only(text: str) -> bool:
    """
    Returns True if the string contains only emojis (including ZWJ sequences and skin tones).
    Spaces are ignored.
    """
    text = text.strip().replace(" ", "")
    if not text:
        return False
    emoji_clusters = regex.findall(r'\X', text)
    return all(cluster in emoji.EMOJI_DATA for cluster in emoji_clusters)

def markdown_to_whatsapp(md_text: str) -> str:
    md_text = re.sub(r"^#{1,6}\s*(.+)$", r"*\1*", md_text, flags=re.MULTILINE)
    md_text = re.sub(r"^\s*[-*+]\s+", "• ", md_text, flags=re.MULTILINE)
    md_text = re.sub(r"^\s*(\d+)\.\s+", r"\1. ", md_text, flags=re.MULTILINE)
    md_text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", md_text)
    md_text = re.sub(r"__(.+?)__", r"_\1_", md_text)
    md_text = md_text.replace("", "")
    md_text = re.sub(r"\n{3,}", "\n\n", md_text)
    return md_text.strip()

# -------------------- Message (Text) Handlers --------------------
async def handle_text_message(phone_number: str, text: str, user_profile: dict) -> str:
    if text.lower() in ["hi", "hello", "hey"]:
        return await format_greeting(user_profile)

    cache_key = normalize_cache_key(f"text:{repr(text)}", "whatsapp", phone_number)
    cached = await get_cache(cache_key)
    if cached:
        logger.info(f"Cache hit for WhatsApp message from {phone_number}")
        return cached["answer"]

    try:
        system_context = await build_personalized_context(user_profile, text)
        matches = await retriever.retrieve(text)
        answer = await generator.generate(text, matches, system_context=system_context)
        if not answer:
            answer = "Sorry, LagosMums is experiencing an issue. Please contact customer support."
    except Exception as e:
        logger.exception(f"Error handling text message for {phone_number}: {e}")
        answer = "Sorry, something went wrong. Please try again later."
        matches = []

    await set_cache(cache_key, {"answer": answer, "matches": matches}, ttl=600)
    return answer

# -------------------- Emoji Handler --------------------
def emojis_to_descriptions(text: str) -> str:
    clusters = regex.findall(r'\X', text)
    descriptions = []
    for cluster in clusters:
        if cluster in emoji.EMOJI_DATA:
            desc = emoji.demojize(cluster).replace(":", "").replace("_", " ")
            descriptions.append(desc)
    return " ".join(descriptions) if descriptions else "user sent emojis"

async def handle_emoji_message(phone_number: str, text: str, user_profile: dict) -> str:
    """
    Interpret emoji-only messages via LLM.
    Uses the emojis themselves as context to avoid 'No relevant context found.'
    """
    random_seed = random.randint(1, 1000)
    cache_key = normalize_cache_key(f"emoji:{repr(text)}:seed:{random_seed}", "whatsapp", phone_number)
    cached = await get_cache(cache_key)
    if cached:
        logger.info(f"Emoji cache hit for {phone_number}: {text}")
        return cached

    descriptive_text = emojis_to_descriptions(text)

    # Ensure some context exists for the generator
    matches = [{"content": f"Emojis sent by user: {descriptive_text}", "source": "emoji"}]

    if user_profile and user_profile.get("name"):
        system_context_prompt = f"You are LagosMums parenting assistant. Respond empathetically and address the user as {user_profile['name']}."
    else:
        system_context_prompt = "You are LagosMums parenting assistant. Respond empathetically."

    user_query = (
        f"The user sent these emojis: {descriptive_text}. "
        f"Interpret their likely emotion or intent and reply short, friendly, empathetic. "
        f"Random seed: {random_seed}"
    )

    # Pass minimal context to the generator
    answer = await generator.generate(
        user_query,
        matches=matches,
        system_context=system_context_prompt
    )

    if not answer:
        answer = "Sorry, I couldn’t interpret that. Could you try again?"

    await set_cache(cache_key, answer, ttl=600)
    logger.info(f"Emoji reply to {phone_number}: {answer[:80]}...")
    return answer

# -------------------- Audio Handler --------------------
async def handle_audio_message(audio_id: str) -> str:
    try:
        access_token = os.getenv("ACCESS_TOKEN")
        openai_api_key = os.getenv("OPENAI_API_KEY")
        client = OpenAI(api_key=openai_api_key)

        async with httpx.AsyncClient(timeout=30) as http_client:
            res = await http_client.get(
                f"https://graph.facebook.com/v13.0/{audio_id}",
                params={"access_token": access_token},
            )
            res.raise_for_status()
            media_url = res.json()["url"]
            audio_res = await http_client.get(media_url, headers={"Authorization": f"Bearer {access_token}"})
            audio_res.raise_for_status()
            audio_bytes = audio_res.content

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

# -------------------- Core Processor --------------------
async def process_incoming_message(payload: dict):
    try:
        for e in payload.get("entry", []):
            for change in e.get("changes", []):
                value = change.get("value", {})
                if "messages" not in value:
                    logger.debug("Non-message event received, ignoring.")
                    continue
                for msg in value.get("messages", []):
                    phone_number = msg["from"]
                    message_id = msg.get("id")
                    msg_type = msg.get("type")
                    last_msg_key = f"whatsapp:last_message:{phone_number}"
                    last_message = await get_cache(last_msg_key)
                    if last_message == message_id:
                        logger.info(f"Duplicate message detected for {phone_number}, skipping.")
                        continue

                    # ---------------- Message Type Handling ----------------

                    if msg_type == "text" and "text" in msg:
                        text = msg["text"]["body"]
                    elif msg_type == "audio" and "audio" in msg:
                        text = await handle_audio_message(msg["audio"]["id"])
                        if not text.strip():
                            await send_whatsapp_text(
                                phone_number,
                                "Sorry, I couldn't understand your audio. Please type your message instead."
                            )
                            await set_cache(last_msg_key, message_id, ttl=300)
                            continue

                    # unsupported media
                    elif msg_type in ["image", "video", "sticker", "document", "location", "contacts"]:
                        await send_whatsapp_text(
                            phone_number,
                            f"Hi! I see you sent a {msg_type}. Currently, I can only process text, emojis, and audio messages. "
                            "Please type your message or send audio, and I'll be happy to help!"
                        )
                        await set_cache(last_msg_key, message_id, ttl=300)
                        logger.info(f"Unsupported message type '{msg_type}' from {phone_number}")
                        continue
                    else:
                        logger.info(f"Unknown message type received: {msg_type}")
                        continue

                    logger.info(f"Received message from {phone_number}: {text} (id={message_id})")

                    user_profile = await get_user_profile(phone_number)

                    if not user_profile or not user_profile.get("registered"):
                        msg_ts = int(msg.get("timestamp", 0))
                        reply = await handle_onboarding(phone_number, text, msg_ts)
                        if reply:
                            await send_whatsapp_text(phone_number, reply)

                        user_profile = await get_user_profile(phone_number)
                        if not user_profile:
                            logger.warning(f"Profile still missing after onboarding for {phone_number}")
                        await set_cache(last_msg_key, message_id, ttl=300)
                        continue


                    await set_cache(last_msg_key, message_id, ttl=300)

                    profile_key = f"user:{phone_number}:profile_sent"
                    send_profile = not await get_cache(profile_key)
                    if send_profile and user_profile:
                        context_profile = user_profile
                        await set_cache(profile_key, True)
                    else:
                        context_profile = {}

                    if not user_profile:
                        logger.warning(f"No user profile found for {phone_number} even after onboarding")

                    if msg_type not in ["text", "audio"]:
                        logger.info(f"Ignoring unsupported message type {msg_type}")

                    if is_emoji_only(text):
                        answer = await handle_emoji_message(phone_number, text, context_profile)
                    else:
                            answer = await handle_text_message(phone_number, text, context_profile)
                    
                    whatsapp_answer = markdown_to_whatsapp(answer)

                    # 1. Send WhatsApp reply ASAP (critical path)
                    await send_whatsapp_text(phone_number, whatsapp_answer)

                    # 2. Offload non-critical tasks to background
                    asyncio.create_task(store_chat_history(
                        user_id=None,
                        phone_number=phone_number,
                        query=text,
                        answer=whatsapp_answer,
                        source="whatsapp"
                    ))

                    asyncio.create_task(set_cache(last_msg_key, message_id, ttl=300))
                    
    except Exception as e:
        logger.exception(f"Background processing failed: {e}")

# -------------------- Webhook Endpoints --------------------
@router.get("/webhook")
async def verify_webhook(request: Request):
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    if mode == "subscribe" and token == WHATSAPP_VERIFY_TOKEN and challenge:
        logger.info("Webhook verified successfully")
        return PlainTextResponse(content=challenge, status_code=200)
    else:
        logger.warning("Webhook verification failed")
        raise HTTPException(status_code=403, detail="Verification failed")
    

@router.post("/webhook")
async def receive_message(request: Request, background_tasks: BackgroundTasks):
    try:
        payload = await request.json()
        logger.debug(f"Incoming WhatsApp payload: {payload}")
        background_tasks.add_task(process_incoming_message, payload)
        return {"status": "ack"}
    except Exception as e:
        logger.exception(f"Error receiving WhatsApp message: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")
