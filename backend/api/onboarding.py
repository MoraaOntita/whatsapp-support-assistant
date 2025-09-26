import logging
import re
import asyncio
from typing import Dict, Any, Optional, Union
from fastapi import HTTPException
from datetime import datetime, timezone
from ..api.rag import retriever, generator
from ..dependencies.supabase_client import supabase
from ..dependencies.supabase_client import store_chat_history
from ..utils.whatsapp_utils import markdown_to_whatsapp

logger = logging.getLogger(__name__)

from datetime import timedelta

STALE_TOLERANCE = timedelta(seconds=5)  # 5-second tolerance


# -----------------------------
# Regex for email validation
# -----------------------------
EMAIL_REGEX = re.compile(r"^[^@]+@[^@]+\.[^@]+$")

# -----------------------------
# Onboarding steps (8 steps)
# -----------------------------
ONBOARDING_FLOW: Dict[int, Dict[str, Any]] = {
    0: {
        "field": "consent",
        "question": (
            "👋 Hello! I’m your *Digital Sav Parenting AI Coach*, here to guide and support you where I can.\n\n"
            "*Data Privacy Notice*\n"
            "Your privacy matters to us. The details you share (like your email, parenting style, or concerns) "
            "are collected only to personalize your experience and provide better support. "
            "We will never sell or misuse your information, and you are always free to skip questions or ask for your data "
            "to be removed at any time.\n\n"
            "*Consent*\n"
            "By replying with *okay*, you agree with our Data Privacy Notice and consent to the collection and use of your "
            "information in line with best privacy practices."
        ),
    },

    1: {
        "field": "email",
        "question": (
            "Great, before we start could you share your Email Address? This will help us offer you personalized resources!"
        ),
    },
    2: {
        "field": "first_name",
        "question": (
            "Lovely to meet you! My name is Sav. "
            "How would you like me to address you?"
        ),
    },
    3: {
        "field": "gender",
        "question": (
            "To get to know you even better, what’s your Gender? "
            "You can choose Male, Female, or Other."
        ),
    },
    4: {
        "field": "consent_optional",
        "question": (
            "For the other questions, feel free to *skip* any if you want — it’s totally okay! 😊\n\n"
            "You can skip at any time by just typing 'skip,' and from there, you can ask me anything!\n\n"
            "If you’re okay to go, just type *okay* and we’ll proceed. Totally up to you!"
        ),
    },
    5: {
        "field": "num_children",
        "question": (
            "How many children do you have? "
        ),
    },
    6: {
        "field": "digital_concerns",
        "question": (
            "I’d love to hear about your top *Digital Concerns* for your kids. "
            "Pick any or all that come to mind (e.g., a,c,f):\n"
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
            "How would you describe your *Parenting Style*? Just pick what feels closest:(e.g., a,b,c or d)\n"
            "a. Strict\nb. Lenient\nc. Balanced\nd. Curious and learning"
        ),
    },
    8: {
        "field": "other_challenges",
        "question": (
            "Thanks for registering, you can now share any parenting challenges or questions you have!"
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
    if not iso_str:
        return None
    try:
        if iso_str.endswith("Z"):
            iso_str = iso_str[:-1] + "+00:00"
        dt = datetime.fromisoformat(iso_str)
        # If naive, assume UTC and make aware
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception as e:
        logger.debug(f"Could not parse ISO timestamp '{iso_str}': {e}")
        return None
    
def parse_whatsapp_ts(ts: Union[str, int]) -> datetime:
    """
    Convert WhatsApp webhook `ts` (epoch seconds) to a timezone-aware UTC datetime.
    """
    return datetime.fromtimestamp(int(ts), tz=timezone.utc)

# -----------------------------
# Validators
# -----------------------------
def validate_consent(value: str) -> Optional[str]:
    if value.strip().lower() in {"ok", "okay", "consent", "yes"}:
        return "consented"
    return None

def validate_email(value: str) -> Optional[str]:
    if EMAIL_REGEX.match(value.strip()):
        return value.strip()
    return None

def validate_gender(value: str) -> Optional[str]:
    val = value.strip().lower()
    if val in {"male", "female", "other"}:
        return val.capitalize()
    return None

def validate_num_children(value: str) -> Optional[int]:
    try:
        num = int(value.strip())
        if 0 <= num <= 20:  # reasonable limit
            return num
    except ValueError:
        pass
    return None

def validate_digital_concerns(value: str) -> Optional[list]:
    codes = [x.strip().lower() for x in value.split(",") if x.strip()]
    choices = [DIGITAL_CONCERNS_MAP[c] for c in codes if c in DIGITAL_CONCERNS_MAP]
    return choices if choices else None

def validate_parenting_style(value: str) -> Optional[str]:
    choice = value.strip().lower()
    return PARENTING_STYLE_MAP.get(choice)


VALIDATORS = {
    0: validate_consent,
    1: validate_email,
    3: validate_gender,
    5: validate_num_children,
    6: validate_digital_concerns,
    7: validate_parenting_style,
}

STEP_ERROR_MESSAGES = {
    0: "Please type *okay* to continue and give your consent.",
    1: "That doesn’t look like a valid email. Please enter a correct email address (e.g., name@example.com).",
    3: "Please select a valid gender: Male, Female, or Other.",
    5: "Please enter a valid number of children (0–20).",
    6: "Please pick at least one valid concern (e.g., 'a,c,f').",
    7: "Please pick one valid parenting style option (a, b, c, or d).",
}


async def handle_onboarding(phone_number: str, user_message: str, message_datetime: Optional[datetime]) -> Optional[str]:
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
    if not isinstance(message_datetime, datetime):
        raise ValueError("message_datetime must be a datetime object")
    msg_dt = message_datetime


    # Step 1: New user
    if not user:
        logger.info(f"New user detected: {phone_number} (creating user record)")
        try:
            await _supabase_insert_user(
                {
                    "phone_number": phone_number,
                    "registration_step": 0,
                    "registered": False,
                    "onboarding_step_started_at": msg_dt.isoformat(),
                }
            )
        except Exception:
            logger.exception("Supabase insert failed")
            raise HTTPException(status_code=500, detail="Database error.")
        return ONBOARDING_FLOW[0]["question"]

    # Already registered
    if user.get("registered"):
        return "You are already registered. You can now chat freely with the Savvy."

    step = user.get("registration_step", 1)
    field = ONBOARDING_FLOW[step]["field"]
    msg = user_message.strip()
    update_data: Dict[str, Any] = {}

    # Guard against stale messages
    step_started = user.get("onboarding_step_started_at")
    if step_started:
        step_started_dt = _parse_iso_timestamp(step_started)

        if step_started_dt:
            # Normalize both timestamps to UTC
            if msg_dt.tzinfo is None:
                msg_dt = msg_dt.replace(tzinfo=timezone.utc)
            else:
                msg_dt = msg_dt.astimezone(timezone.utc)

            if step_started_dt.tzinfo is None:
                step_started_dt = step_started_dt.replace(tzinfo=timezone.utc)
            else:
                step_started_dt = step_started_dt.astimezone(timezone.utc)

            # No stale check anymore – we always accept the message
            logger.debug(
                f"Processing onboarding message for {phone_number}: "
                f"msg_at={msg_dt.isoformat()} step_started={step_started_dt.isoformat()}"
            )


    # --- Skip handling ---
    if msg.lower() == "skip":
        if step <= 3:
            # Mandatory steps cannot be skipped
            return "This step is required to complete your registration. Please provide an answer."
        else:
            # For optional steps, treat skip as empty response
            logger.info(f"User {phone_number} skipped step {step} ({field})")
            update_data[field] = None  # or "skipped"
            next_step = step + 1
            update_data["registration_step"] = next_step
            update_data["onboarding_step_started_at"] = msg_dt.isoformat()

            if next_step > len(ONBOARDING_FLOW) - 1:
                # reached last step → mark as registered and trigger LLM
                update_data["registered"] = True

            try:
                await _supabase_update_user(user["id"], update_data)
            except Exception:
                logger.exception("Supabase update failed during skip")
                raise HTTPException(status_code=500, detail="Database update error.")

            # If skipping the final step, still go to LLM with empty challenges
            if step == len(ONBOARDING_FLOW) - 1:
                msg = "I don't have any challenges to share right now."
                matches = [{"content": f"User shared parenting challenges: {msg}", "source": "onboarding"}]
                system_context = "You are a warm and empathetic parenting assistant. Respond kindly and supportively."
                try:
                    answer = await generator.generate(query=msg, matches=matches, system_context=system_context)
                    answer = markdown_to_whatsapp(answer)
                except Exception as e:
                    logger.exception(f"LLM failed on skip final step for {phone_number}: {e}")
                    answer = "Thanks for sharing! I’ll be here whenever you want to chat more."

                asyncio.create_task(
                    store_chat_history(
                        user_id=user["id"],
                        phone_number=phone_number,
                        query=msg,
                        answer=answer,
                        source="onboarding"
                    )
                )
                return answer

            # otherwise → continue to next step
            return ONBOARDING_FLOW[next_step]["question"]

    # -----------------------------
    # Step-specific validation
    # -----------------------------

    validator = VALIDATORS.get(step)
    if validator:
        validated = validator(msg)
        if validated is None:
            error_msg = STEP_ERROR_MESSAGES.get(step, "Sorry, I didn’t understand that.")
            return error_msg
        update_data[field] = validated
    else:
        update_data[field] = msg


    # Prepare next step metadata
    next_step = step + 1
    update_data["registration_step"] = next_step
    update_data["onboarding_step_started_at"] = msg_dt.isoformat()
    if next_step > len(ONBOARDING_FLOW):
        update_data["registered"] = True

    try:
        await _supabase_update_user(user["id"], update_data)
        logger.info(f"User {phone_number} completed step {step}: {field}={update_data.get(field)}")
    except Exception:
        logger.exception("Supabase update failed")
        raise HTTPException(status_code=500, detail="Database update error.")

    if step == len(ONBOARDING_FLOW) - 1:
        update_data["registered"] = True
        try:
            await _supabase_update_user(user["id"], update_data)
        except Exception:
            logger.exception("Supabase update failed at final step")
            raise HTTPException(status_code=500, detail="Database update error.")

        # Generate reply with LLM
        try:
            matches = [{"content": f"User shared parenting challenges: {msg}", "source": "onboarding"}]
            system_context = "You are a warm and empathetic parenting assistant. Respond to the parent’s concerns kindly and supportively."
            answer = await generator.generate(
                query=msg,
                matches=matches,
                system_context=system_context
            )
            # sanitize markdown like WhatsApp
            answer = markdown_to_whatsapp(answer)
        except Exception as e:
            logger.exception(f"LLM failed on final onboarding step for {phone_number}: {e}")
            answer = "Thanks for sharing! I’ll be here whenever you want to chat more."

        # Store LLM response
        asyncio.create_task(
            store_chat_history(
                user_id=user["id"],
                phone_number=phone_number,
                query=msg,
                answer=answer,
                source="onboarding"
            )
        )

        return answer
    
