import os
import logging
import asyncio
from typing import Any, Dict, List, Optional

from openai import OpenAI
from ai_layer.rag.generation.prompts import build_messages

logger = logging.getLogger(__name__)


class RAGGenerator:
    """
    RAG generator component.
    Responsible for turning a user query + retrieved matches into a final answer via an LLM.

    Example:
        gen = RAGGenerator(config)
        answer = await gen.generate(query, matches)
    """

    def __init__(self, config: Dict[str, Any], api_key: Optional[str] = None):
        if not isinstance(config, dict):
            raise ValueError("config must be a dict (load_config() result)")

        gen_cfg = config.get("generation", {})

        # Generation config with sensible defaults
        self.model: str = gen_cfg.get("model", "gpt-4.1-mini")
        self.temperature: float = float(gen_cfg.get("temperature", 0.3))
        self.max_tokens: int = int(
            gen_cfg.get("max_completion_tokens", gen_cfg.get("max_tokens", 512))
        )
        self.timeout: int = int(gen_cfg.get("timeout_seconds", 30))
        self.max_retries: int = int(gen_cfg.get("max_retries", 3))
        self.backoff_base: float = float(gen_cfg.get("backoff_base_seconds", 1.0))

        # API key from argument or environment
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise EnvironmentError("OPENAI_API_KEY is required (env or passed into RAGGenerator)")

        # OpenAI client
        self.client = OpenAI(api_key=self.api_key)

        logger.debug(
            "RAGGenerator initialized: model=%s temp=%s max_tokens=%s timeout=%s retries=%s",
            self.model, self.temperature, self.max_tokens, self.timeout, self.max_retries,
        )

    @staticmethod
    def _extract_text_from_match(match: Any) -> str:
        """
        Extract a text string from a retrieval match.
        Defensive to support various return shapes.
        """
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

    async def generate(self, query: str, matches: List[Any]) -> str:
        """
        Generate an answer based on the query and retrieved matches.
        """
        if not isinstance(query, str) or not query.strip():
            logger.warning("Empty/invalid query passed to generate()")
            return "Query cannot be empty."

        retrieved_texts: List[str] = []
        for m in matches or []:
            text = self._extract_text_from_match(m)
            if text:
                retrieved_texts.append(text)

        if not retrieved_texts:
            logger.info("No retrieved context provided to generator.")
            return "No relevant context found."

        messages = build_messages(query, retrieved_texts)

        attempt = 0
        last_exception: Optional[Exception] = None
        while attempt < self.max_retries:
            attempt += 1
            try:
                logger.info("Calling OpenAI (model=%s) attempt=%d/%d", self.model, attempt, self.max_retries)

                response = await asyncio.to_thread(
                    self.client.chat.completions.create,
                    model=self.model,
                    messages=messages,
                    temperature=self.temperature,
                    max_completion_tokens=self.max_tokens,
                    timeout=self.timeout
                )

                if not response:
                    raise RuntimeError("OpenAI client returned empty response")

                content = ""
                try:
                    content = response.choices[0].message.content.strip()
                except Exception:
                    try:
                        content = response["choices"][0]["message"]["content"].strip()
                    except Exception:
                        content = str(response).strip()

                logger.info("Generation successful (attempt=%d) length=%d chars", attempt, len(content))
                return content

            except Exception as exc:
                last_exception = exc
                logger.exception("Generation attempt %d/%d failed: %s", attempt, self.max_retries, exc)

                if attempt < self.max_retries:
                    backoff = self.backoff_base * (2 ** (attempt - 1))
                    logger.debug("Sleeping for %.2f seconds before retry", backoff)
                    await asyncio.sleep(backoff)
                else:
                    logger.error("Max retries reached for generation.")

        msg = f"Failed to generate answer after {self.max_retries} attempts: {last_exception}"
        logger.error(msg)
        return msg
