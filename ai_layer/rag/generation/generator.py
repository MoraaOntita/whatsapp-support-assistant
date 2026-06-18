import os
import regex
import logging
import asyncio
from typing import Any, Dict, List, Optional
from hashlib import sha256

from openai import OpenAI
from ai_layer.rag.generation.prompts import build_messages
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

def is_emoji_only(text: str) -> bool:
    """
    Returns True if the string contains only emojis (including ZWJ sequences and skin tones).
    Spaces are ignored.
    """
    emoji_pattern = regex.compile(r'^\p{Emoji}+$', regex.UNICODE)
    return bool(text.strip()) and bool(emoji_pattern.fullmatch(text.strip()))

class RAGGenerator:
    def __init__(self, config: Dict[str, Any], api_key: Optional[str] = None):
        if not isinstance(config, dict):
            raise ValueError("config must be a dict (load_config() result)")

        gen_cfg = config.get("generation", {})

        self.model: str = gen_cfg.get("model", "gpt-4o-mini")
        self.temperature: float = float(gen_cfg.get("temperature", 0.7))
        self.max_tokens: int = int(gen_cfg.get("max_completion_tokens", gen_cfg.get("max_tokens", 512)))
        self.timeout: int = int(gen_cfg.get("timeout", 30))
        self.max_retries: int = int(gen_cfg.get("max_retries", 3))
        self.backoff_base: float = float(gen_cfg.get("backoff_base", 1.0))
        self.short_response_tokens: int = int(gen_cfg.get("short_response_tokens", 120))

        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise EnvironmentError("OPENAI_API_KEY is required (env or passed into RAGGenerator)")

        self.client = OpenAI(api_key=self.api_key)

        self._answer_cache: Dict[str, str] = {}

        logger.debug(
            "RAGGenerator initialized: model=%s temp=%s max_tokens=%s timeout=%s retries=%s",
            self.model, self.temperature, self.max_tokens, self.timeout, self.max_retries,
        )

    def _extract_text_from_match(self, match: Any) -> str:
        if hasattr(match, "page_content"):
            try:
                return (match.page_content or "").strip()
            except Exception:
                pass

        if isinstance(match, dict):
            for key in ("page_content", "content", "text"):
                if key in match and isinstance(match[key], str):
                    return match[key].strip()
            meta = match.get("metadata")
            if isinstance(meta, dict):
                for key in ("text", "page_text", "content"):
                    if key in meta and isinstance(meta[key], str):
                        return meta[key].strip()

        meta = getattr(match, "metadata", None)
        if isinstance(meta, dict):
            for key in ("text", "page_text", "content"):
                if key in meta and isinstance(meta[key], str):
                    return meta[key].strip()

        try:
            return str(match).strip()
        except Exception:
            return ""

    def _hash_inputs(self, query: str, retrieved_texts: List[str]) -> str:
        combined = query + "|" + "|".join(retrieved_texts)
        return sha256(combined.encode("utf-8")).hexdigest()

    async def _generate_completion(self, messages, streaming=False, max_tokens_override: Optional[int] = None):
        max_tokens = max_tokens_override or self.max_tokens 
        if streaming:
            collected_chunks = []

            def sync_stream():
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=self.temperature,
                    max_tokens=max_tokens,
                    timeout=self.timeout,
                    stream=True,
                )
                collected_chunks = []
                for chunk in response:
                    delta = getattr(chunk.choices[0].delta, "content", "") or ""
                    collected_chunks.append(delta)
                return "".join(collected_chunks).strip()
            
        
            content = await asyncio.to_thread(sync_stream)
            return content

        else:
            response = await asyncio.to_thread(self.client.chat.completions.create,
                                            model=self.model,
                                            messages=messages,
                                            temperature=self.temperature,
                                            max_tokens=max_tokens,
                                            timeout=self.timeout)
            # Correct extraction for new SDK
            content = response.choices[0].message.content if response.choices and response.choices[0].message.content else ""
            return content


    async def generate(self, query: str, matches: List[Any], use_streaming: bool = False, system_context: Optional[str] = None, short_response: bool = False,) -> str:
        if not isinstance(query, str) or not query.strip():
            logger.warning("Empty/invalid query passed to generate()")
            return "Query cannot be empty."

        retrieved_texts = [
            self._extract_text_from_match(m)
            for m in (matches or [])
            if self._extract_text_from_match(m)
        ]
        if not retrieved_texts:
            logger.info("No retrieved context provided to generator.")
            return "No relevant context found."

        # Only use cache if query is NOT emoji-only
        if not is_emoji_only(query):
            cache_key = self._hash_inputs(query, retrieved_texts)
            if cache_key in self._answer_cache:
                logger.info("Cache hit for generated answer.")
                return self._answer_cache[cache_key]
        else:
            logger.info("Bypassing cache for emoji-only query.")

        messages = build_messages(query, retrieved_texts, system_context=system_context)

        attempt = 0
        last_exception: Optional[Exception] = None

        while attempt < self.max_retries:
            attempt += 1
            try:
                logger.info(
                    f"Calling OpenAI (model={self.model}) attempt {attempt}/{self.max_retries} "
                    f"(streaming={use_streaming})"
                )
                max_tokens_override = self.short_response_tokens if short_response else None
                content = await self._generate_completion(
                    messages, streaming=use_streaming, max_tokens_override=max_tokens_override
                )

                # Safely handle None or empty string
                if not content:
                    raise ValueError("Generated content is empty or None")

                logger.info(
                    f"Generation successful (attempt={attempt}) length={len(content)} chars"
                )

                # Save to cache only if not emoji-only
                if not is_emoji_only(query):
                    self._answer_cache[cache_key] = content

                return content

            except Exception as exc:
                last_exception = exc
                logger.exception(
                    f"Generation attempt {attempt}/{self.max_retries} failed: {exc}"
                )
                if attempt < self.max_retries:
                    backoff = self.backoff_base * (2 ** (attempt - 1))
                    logger.debug(f"Sleeping for {backoff:.2f} seconds before retry")
                    await asyncio.sleep(backoff)
                else:
                    logger.error("Max retries reached for generation.")

        # Fallback message for the user
        user_friendly_msg = (
            "Sorry, we are experiencing technical issues and cannot process your request right now. "
            "Please contact LagosMums customer support at +1 555 189 0655 for assistance."
        )
        logger.error(
            f"Failed to generate answer after {self.max_retries} attempts: {last_exception}"
        )
        return user_friendly_msg