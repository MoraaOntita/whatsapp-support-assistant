import logging
import re
import asyncio
from typing import Dict, Any, Optional
from fastapi import HTTPException
from datetime import datetime, timezone
from ..dependencies.supabase_client import supabase

logger = logging.getLogger(__name__)

# -----------------------------
# Regex for email validation
# -----------------------------
EMAIL_REGEX = re.compile(r"^[^@]+@[^@]+\.[^@]+$")

# -----------------------------
# Onboarding steps (8 steps)
# -----------------------------
ONBOARDING_FLOW: Dict[int, Dict[str, Any]] = {
    1: {
        "field": "email",
        "question": (
            "Hey! I’m your AI parenting buddy, and I’d love to get to know you better. "
            "Could you share your *Email Address*? This will help us sign you in and give you a better experience!"
        ),
    },
    2: {
        "field": "first_name",
        "question": (
            "Yay, thank you! My name is Sav. "
            "How would you like me to address you?"
        ),
    },
    3: {
        "field": "gender",
        "question": (
            "To get to know you even better, what’s your *Gender*? "
            "You can choose Male, Female, or Other."
        ),
    },
    4: {
        "field": "consent_optional",
        "question": (
            "For the other questions, feel free to *skip* any if you want — it’s totally okay! 😊\n\n"
            "But if you give them a try, I’ll create a more personalized and helpful experience for you. "
            "You can skip at any time by just typing 'skip,' and from there, you can ask me anything!\n\n"
            "If you’re okay to go, just type *okay* and we’ll proceed. Totally up to you!"
        ),
    },
    5: {
        "field": "num_children",
        "question": (
            "I personally don’t have kids, but maybe you do? "
            "If so, how many wonderful little ones are keeping you busy these days?"
        ),
    },
    6: {
        "field": "digital_concerns",
        "question": (
            "I’d love to hear about your top *Digital Concerns* for your kids. "
            "Pick any that come to mind (e.g., a,c,f):\n"
            "a. Screen Addiction\n"
            "b. Online Safety\n"
            "c. AI Companions\n"
            "d. Cyberbullying\n"
            "e. Porn Exposure\n"
            "f. Mental Health\n"
            "g. Video Games"
        ),
    },
    7: {
        "field": "parenting_style",
        "question": (
            "How would you describe your *Parenting Style*? Just pick what feels closest:\n"
            "a. Strict\nb. Lenient\nc. Balanced\nd. Curious and learning"
        ),
    },
    8: {
        "field": "other_challenges",
        "question": (
            "Almost done! Is there anything else about parenting challenges or questions you’d like to share? "
            "I’m all ears 👂💛"
        ),
    },
}

DIGITAL_CONCERNS_MAP = {
    "a": "Screen Addiction",
    "b": "Online Safety",
    "c": "AI Companions",
    "d": "Cyberbullying",
    "e": "Porn Exposure",
    "f": "Mental Health",
    "g": "Video Games",
}

PARENTING_STYLE_MAP = {
    "a": "Strict",
    "b": "Lenient",
    "c": "Balanced",
    "d": "Curious and learning",
}


async def _supabase_select_user(phone_number: str):
    # run the blocking supabase call off the event loop
    return await asyncio.to_thread(
        lambda: supabase.table("users").select("*").eq("phone_number", phone_number).execute()
    )

async def _supabase_insert_user(payload: dict):
    return await asyncio.to_thread(lambda: supabase.table("users").insert(payload).execute())

async def _supabase_update_user(user_id: Any, update_data: Dict[str, Any]):
    return await asyncio.to_thread(lambda: supabase.table("users").update(update_data).eq("id", user_id).execute())

def _parse_iso_timestamp(iso_str: str) -> Optional[datetime]:
    # handle trailing Z (UTC) and other formats
    if not iso_str:
        return None
    try:
        # some stores write 'Z' (Zulu) which fromisoformat can't handle -> convert
        if iso_str.endswith("Z"):
            iso_str = iso_str[:-1] + "+00:00"
        return datetime.fromisoformat(iso_str)
    except Exception as e:
        logger.debug(f"Could not parse ISO timestamp '{iso_str}': {e}")
        return None

async def handle_onboarding(phone_number: str, user_message: str, message_timestamp: Optional[int]) -> Optional[str]:
    """
    Returns the reply text to send, or None to indicate the message should be ignored (stale).
    """
    try:
        res = await _supabase_select_user(phone_number)
    except Exception as e:
        logger.exception("Supabase query failed")
        raise HTTPException(status_code=500, detail="Database error. Please try again later.")

    user = res.data[0] if getattr(res, "data", None) else None

    # normalize timestamp: if missing, treat as "now" (don't mark as stale)
    try:
        if message_timestamp in (None, 0):
            msg_dt = datetime.now(timezone.utc)
        else:
            ts = int(message_timestamp)
            if ts > 1e12:  # milliseconds
                ts = ts // 1000
            msg_dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    except Exception:
        msg_dt = datetime.now(timezone.utc)

    # Step 1: New user
    if not user:
        logger.info(f"New user detected: {phone_number} (creating user record)")
        try:
            await _supabase_insert_user(
                {
                    "phone_number": phone_number,
                    "registration_step": 1,
                    "registered": False,
                    "onboarding_step_started_at": datetime.now(timezone.utc).isoformat(),
                }
            )
        except Exception:
            logger.exception("Supabase insert failed")
            raise HTTPException(status_code=500, detail="Database error.")
        return ONBOARDING_FLOW[1]["question"]

    # Already registered
    if user.get("registered"):
        return "You are already registered. You can now chat freely with the bot."

    step = user.get("registration_step", 1)
    field = ONBOARDING_FLOW[step]["field"]
    msg = user_message.strip()
    update_data: Dict[str, Any] = {}

    # Guard against stale messages
    step_started = user.get("onboarding_step_started_at")
    if step_started:
        step_started_dt = _parse_iso_timestamp(step_started)
        if step_started_dt and msg_dt < step_started_dt:
            logger.info(
                f"Ignoring stale onboarding message for {phone_number}: msg_at={msg_dt.isoformat()} "
                f"step_started={step_started_dt.isoformat()}"
            )
            return None

    # --- Global skip for optional steps (5–8) ---
    if msg.lower() == "skip" and step >= 5:
        logger.info(f"User {phone_number} skipped step {step} ({field})")
        update_data[field] = None
    else:
        # normal validation...
        if field == "email":
            if not EMAIL_REGEX.match(msg):
                return "That doesn't look like a valid email. Please try again."
            update_data[field] = msg.lower()
        elif field == "gender":
            if msg.lower() not in {"male", "female", "other"}:
                return "Please reply with Male, Female, or Other."
            update_data[field] = msg.capitalize()
        elif field == "consent_optional":
            if msg.lower() not in {"okay", "skip"}:
                return "Please reply with 'okay' to continue or 'skip' if you’d rather not."
            update_data[field] = True if msg.lower() == "okay" else False
        elif field == "num_children":
            try:
                update_data[field] = int(msg)
            except ValueError:
                return "Please provide a valid number for children."
        elif field == "digital_concerns":
            selections = [x.strip().lower() for x in msg.split(",")]
            mapped = [DIGITAL_CONCERNS_MAP.get(x) for x in selections if x in DIGITAL_CONCERNS_MAP]
            if not mapped:
                return (
                    "Please reply with at least one valid choice (a–g):\n"
                    "a. Screen Addiction\n"
                    "b. Online Safety\n"
                    "c. AI Companions\n"
                    "d. Cyberbullying\n"
                    "e. Porn Exposure\n"
                    "f. Mental Health\n"
                    "g. Video Games"
                )
            update_data[field] = mapped
        elif field == "parenting_style":
            mapped = PARENTING_STYLE_MAP.get(msg.lower())
            if not mapped:
                return (
                    "Invalid choice. Please reply with a, b, c, or d:\n"
                    "a. Strict\nb. Lenient\nc. Balanced\nd. Curious and learning"
                )
            update_data[field] = mapped
        else:
            update_data[field] = msg

    # Prepare next step metadata
    next_step = step + 1
    update_data["registration_step"] = next_step
    update_data["onboarding_step_started_at"] = datetime.now(timezone.utc).isoformat()
    if next_step > len(ONBOARDING_FLOW):
        update_data["registered"] = True

    try:
        await _supabase_update_user(user["id"], update_data)
        logger.info(f"User {phone_number} completed step {step}: {field}={update_data.get(field)}")
    except Exception:
        logger.exception("Supabase update failed")
        raise HTTPException(status_code=500, detail="Database update error.")

    # Return next question or completion
    if next_step > len(ONBOARDING_FLOW):
        return "Thanks for registering! I’m here to chat whenever you’re ready. What’s on your mind today?"
    else:
        return ONBOARDING_FLOW[next_step]["question"]
