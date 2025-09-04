import os
import asyncio
import logging
from pathlib import Path
from typing import List

from openai import OpenAI
from llama_index.core import Document
from dotenv import load_dotenv
from tenacity import retry, wait_random_exponential, stop_after_attempt
from more_itertools import chunked

from embeddings.config_loader import load_config

load_dotenv()
logger = logging.getLogger(__name__)

client = OpenAI()


async def generate_embeddings(config_path: Path, documents: List[Document]) -> List[Document]:
    """Generate embeddings for a list of documents.

    Args:
        config_path: Path to YAML config file.
        documents: List of LlamaIndex Document objects.

    Returns:
        List of Document objects with embeddings stored in metadata.
    """
    logger.info("Entered generate_embeddings()")

    # Load config
    config = load_config(config_path)
    model_name = config["embedding"]["model_name"]
    batch_size = config["embedding"].get("batch_size", 50)
    store_text = config["embedding"].get("store_text_in_metadata", False)

    texts = [doc.text for doc in documents]

    @retry(wait=wait_random_exponential(min=1, max=60), stop=stop_after_attempt(6))
    def sync_embed(texts_batch: List[str]) -> List[List[float]]:
        """Blocking embedding call with retry logic."""
        response = client.embeddings.create(
            model=model_name,
            input=texts_batch,
        )
        return [item.embedding for item in response.data]

    async def embed_batch(batch: List[str]) -> List[List[float]]:
        """Run sync embed in a thread executor."""
        return await asyncio.to_thread(sync_embed, batch)

    # Process in batches with parallel execution
    tasks = [embed_batch(batch) for batch in chunked(texts, batch_size)]
    results = await asyncio.gather(*tasks)

    embeddings = [emb for batch in results for emb in batch]

    # Attach embeddings to documents
    for doc, embedding in zip(documents, embeddings):
        if doc.metadata is None:
            doc.metadata = {}
        doc.metadata["embedding"] = embedding
        if store_text:
            doc.metadata["text"] = doc.text

    logger.info("Embeddings generated for %d documents.", len(documents))
    return documents
