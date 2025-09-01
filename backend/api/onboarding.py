import logging
from typing import Optional, Tuple, Dict, Any
from fastapi import HTTPException
from ..dependencies.supabase_client import supabase

logger = logging.getLogger(__name__)

# Onboarding steps mapped to DB columns and the questions to ask
ONBOARDING_FLOW: Dict[int, Dict[str, Any]] = {
    1: {"field": "email", "question": "Welcome! This is LagosMum AI Assistant. Could you please provide your *Email* for registration?"},
    2: {"field": "first_name", "question": "Awesome! What is your *First Name*?"},
    3: {"field": "surname", "question": "Thanks. What is your *Surname/Second Name*?"},
    4: {
        "field": "phone_number",
        "question": "Can you confirm your *WhatsApp number*? You can type 'skip' if it's the same number you're using.",
    },
    5: {"field": "gender", "question": "What is your *Gender* (Male/Female/Other)?"},
    6: {"field": "country", "question": "Which *Country* are you joining us from?"},
    7: {"field": "num_children", "question": "How many *Children* do you have?"},
    8: {
        "field": "digital_concerns",
        "question": (
            "What are your top *Digital Concerns*? Reply with letters (e.g., a,c,f)\n"
            "a. Screen Addiction\n"
            "b. Online Safety\n"
            "c. AI Companions\n"
            "d. Cyberbullying\n"
            "e. Porn Exposure\n"
            "f. Mental Health\n"
            "g. Video Games"
        ),
    },
    9: {
        "field": "parenting_style",
        "question": (
            "How would you describe your *Parenting Approach*?\n"
            "a. Strict\nb. Lenient\nc. Balanced\nd. Curious and learning"
        ),
    },
    10: {
        "field": "other_challenges",
        "question": "Finally, is there anything else about parenting challenges or questions you'd like to share with me?",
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


async def handle_onboarding(phone_number: str, user_message: str) -> str:
    """
    Handle onboarding logic for WhatsApp users.
    Returns the next question or a completion message.
    """

    # Step 1: Check if user exists
    res = supabase.table("users").select("*").eq("phone_number", phone_number).execute()
    user = res.data[0] if res.data else None

    if not user:
        # New user → create initial record
        logger.info(f"New user detected: {phone_number}")
        supabase.table("users").insert(
            {"phone_number": phone_number, "registration_step": 1, "registered": False}
        ).execute()
        return ONBOARDING_FLOW[1]["question"]

    if user.get("registered"):
        # Already registered → should not be in onboarding
        return "You are already registered. You can now chat freely with the bot."

    step = user.get("registration_step", 1)
    field = ONBOARDING_FLOW[step]["field"]

    # Step 2: Save the response based on field type
    update_data: Dict[str, Any] = {}

    if field == "digital_concerns":
        selections = [x.strip().lower() for x in user_message.split(",")]
        mapped = [DIGITAL_CONCERNS_MAP.get(x) for x in selections if x in DIGITAL_CONCERNS_MAP]
        update_data[field] = mapped
    elif field == "parenting_style":
        mapped = PARENTING_STYLE_MAP.get(user_message.strip().lower())
        if not mapped:
            return "Invalid choice. Please reply with a, b, c, or d."
        update_data[field] = mapped
    elif field == "num_children":
        try:
            update_data[field] = int(user_message.strip())
        except ValueError:
            return "Please provide a valid number for children."
    elif field == "phone_number" and user_message.strip().lower() == "skip":
        # Keep the WhatsApp number so user can still be identified
        update_data[field] = phone_number
    else:
        update_data[field] = user_message.strip()

    # Step 3: Update DB
    next_step = step + 1
    update_data["registration_step"] = next_step
    if next_step > len(ONBOARDING_FLOW):
        update_data["registered"] = True

    supabase.table("users").update(update_data).eq("id", user["id"]).execute()

    # Step 4: Return next question or completion message
    if next_step > len(ONBOARDING_FLOW):
        return (
            "Thank you for registering! You can now chat freely with the bot."
        )
    else:
        return ONBOARDING_FLOW[next_step]["question"]
