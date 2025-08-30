import logging
from typing import List, Optional
from pydantic import BaseModel

logger = logging.getLogger(__name__)


class UserProfile(BaseModel):
    """Validated user profile schema from Supabase."""
    first_name: Optional[str] = None
    parenting_style: Optional[str] = None
    num_children: Optional[int] = None
    digital_concerns: Optional[List[str]] = None
    gender: Optional[str] = None
    country: Optional[str] = None
    other_challenges: Optional[str] = None


async def build_personalized_context(user_data: dict, user_query: str) -> str:
    """
    Build a personalized system context for the chatbot based on onboarding data.

    Args:
        user_data (dict): Raw user profile from Supabase.
        user_query (str): The incoming query from the user.

    Returns:
        str: A context string to prepend to the chatbot prompt.
    """
    if not user_data:
        logger.warning("No user profile found. Returning default context")
        return f"The user asked: {user_query}"

    try:
        user = UserProfile(**user_data)  # validate and normalize
    except Exception as e:
        logger.error("Failed to validate user profile", extra={"error": str(e), "user_data": user_data})
        return f"The user asked: {user_query}"

    # Extract with safe defaults
    name = user.first_name or "Parent"

    notes = [f"User's name is {name}."]
    if user.parenting_style:
        notes.append(f"Their parenting style is {user.parenting_style}.")
    if user.num_children is not None:
        notes.append(f"They have {user.num_children} child(ren).")
    if user.digital_concerns:
        notes.append(f"They are concerned about: {', '.join(user.digital_concerns)}.")
    if user.gender:
        notes.append(f"Gender: {user.gender}.")
    if user.country:
        notes.append(f"Located in {user.country}.")
    if user.other_challenges:
        notes.append(f"Other challenges: {user.other_challenges}.")

    personalization_context = " ".join(notes)

    system_context = (
        f"You are LagosMums, a helpful parenting assistant. "
        f"Here are details about the user to guide personalization:\n"
        f"{personalization_context}\n\n"
        f"The user asked: {user_query}"
    )

    return system_context


async def format_greeting(user_data: dict) -> str:
    """
    Generate a personalized greeting message for WhatsApp responses.

    Args:
        user_data (dict): Raw user profile from Supabase.

    Returns:
        str: Personalized greeting text.
    """
    if not user_data:
        return "Hello! How can I support you today?"

    try:
        user = UserProfile(**user_data)  # validation
    except Exception as e:
        logger.error("Failed to validate user profile for greeting", extra={"error": str(e), "user_data": user_data})
        return "Hello! How can I support you today?"

    name = user.first_name or "Parent"

    if user.parenting_style:
        return f"Hello {name}! As a {user.parenting_style} parent, how can I support you today?"
    else:
        return f"Hello {name}! How can I support you today?"
