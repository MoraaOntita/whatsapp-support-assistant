import os
import logging
from typing import List
from openai import OpenAI
import asyncio
from dotenv import load_dotenv

from ai_layer.retrieval.retriever import RAGRetriever
from ai_layer.generation.prompts import build_messages

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configurable defaults via environment (optional)
DEFAULT_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
DEFAULT_TEMPERATURE = float(os.getenv("OPENAI_TEMPERATURE", "0.3"))
DEFAULT_MAX_COMPLETION_TOKENS = int(os.getenv("OPENAI_MAX_COMPLETION_TOKENS", "512"))


class Generator:
    def __init__(self, openai_api_key: str = None, model: str = DEFAULT_MODEL):
        """
        openai_api_key: if not supplied, will try OPENAI_API_KEY from environment.
        model: default set via env or DEFAULT_MODEL above.
        """
        api_key = openai_api_key or os.getenv("OPENAI_API_KEY")
        if not api_key:
            logger.warning("No OpenAI API key provided. Set OPENAI_API_KEY in env or pass to Generator.")
        self.client = OpenAI(api_key=api_key)
        self.model = model

    async def generate_answer(self, query: str, retrieved_texts: List[str]) -> str:
        """
        Build messages via prompts.build_messages, call the OpenAI chat completions endpoint,
        and return the assistant's text. Handles and logs exceptions.
        """
        messages = build_messages(query, retrieved_texts)

        logger.info("Sending prompt to OpenAI (model=%s)...", self.model)
        try:
            # Use asyncio.to_thread to call the blocking SDK in an async function.
            response = await asyncio.to_thread(
                self.client.chat.completions.create,
                model=self.model,
                messages=messages,
                temperature=DEFAULT_TEMPERATURE,
                max_completion_tokens=DEFAULT_MAX_COMPLETION_TOKENS,
            )
        except Exception as exc:
            logger.exception("OpenAI request failed")
            # Return a friendly error so the caller can print it; could raise if you prefer.
            return f"Error generating answer: {exc}"

        # Extract assistant content safely
        try:
            answer = response.choices[0].message.content.strip()
        except Exception as exc:
            logger.exception("Failed to parse OpenAI response")
            return "Failed to parse model response."

        logger.info("Generation complete (length=%d chars).", len(answer))
        return answer


async def main():
    retriever = RAGRetriever()
    generator = Generator()

    print("Welcome to LagosMum AI RAG! Type your query and press Enter. Type 'exit' to quit.")

    while True:
        query = input("\nEnter your query: ").strip()
        if query.lower() == "exit":
            print("Goodbye!")
            break
        if not query:
            print("Please enter a non-empty query.")
            continue

        # retrieve() is expected to be async and to return match-like objects with metadata.
        try:
            matches = await retriever.retrieve(query)
        except Exception as exc:
            logger.exception("Retriever failed")
            print("Error retrieving context:", exc)
            continue

        # Safely pull the 'text' field from metadata for each match
        retrieved_texts = [
            m.metadata.get("text", "")
            for m in matches
            if getattr(m, "metadata", None) and "text" in m.metadata
        ]

        if not retrieved_texts:
            print("No relevant context found. Try rephrasing your query.")
            continue

        answer = await generator.generate_answer(query, retrieved_texts)
        print("\nGenerated answer:\n", answer)


if __name__ == "__main__":
    asyncio.run(main())
