import asyncio
import logging
import os
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv
from llama_index.core import Document
from pinecone import Pinecone, ServerlessSpec
import yaml
from more_itertools import chunked
from tenacity import retry, wait_random_exponential, stop_after_attempt

load_dotenv()

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s - %(message)s"
)


async def upload_to_pinecone(
    documents: List[Document],
    index_name: Optional[str] = None,
    environment: Optional[str] = None,
    metric: Optional[str] = None,
    dimension: Optional[int] = None,
    config_path: Optional[Path] = None,
):
    """
    Upload pre-embedded Document objects to Pinecone index in batches.
    Handles index creation, retries, and skips already existing vectors.
    """
    if not documents:
        raise ValueError("No documents provided for upload.")

    # --- Load Pinecone config ---
    index_name = index_name or os.getenv("PINECONE_INDEX_NAME")
    environment = environment or os.getenv("PINECONE_ENVIRONMENT")
    api_key = os.getenv("PINECONE_API_KEY")

    if not api_key:
        raise ValueError("Missing Pinecone API key (PINECONE_API_KEY).")
    if not index_name or not environment:
        raise ValueError("Missing index_name or environment. Provide via arguments or .env file.")

    if not config_path:
        config_path = Path(__file__).parent.parent / "embeddings" / "config.yaml"

    with config_path.open("r") as f:
        config = yaml.safe_load(f)

    dimension = dimension or config.get("pinecone", {}).get("dimension")
    metric = metric or config.get("pinecone", {}).get("metric", "cosine")
    batch_size = config.get("pinecone", {}).get("batch_size", 100)

    if not isinstance(dimension, int) or dimension <= 0:
        raise ValueError(f"Invalid dimension: {dimension}")

    logger.info(f"Creating Pinecone client with index '{index_name}', dimension={dimension}, metric={metric}, env={environment}")

    pc = Pinecone(api_key=api_key)
    existing_indexes = [idx.name for idx in pc.list_indexes().indexes]

    if index_name not in existing_indexes:
        logger.info(f"Pinecone index '{index_name}' not found. Creating new index...")
        pc.create_index(
            name=index_name,
            dimension=dimension,
            metric=metric,
            vector_type="dense",
            spec=ServerlessSpec(cloud="aws", region=environment),
        )
        await asyncio.sleep(5)  # consider polling describe_index instead of fixed sleep

    pinecone_index = pc.Index(index_name)

    # --- Collect deterministic IDs ---
    doc_ids = []
    for i, doc in enumerate(documents):
        vector_id = doc.metadata.get("id")
        if not vector_id:
            raise ValueError(f"Document {i} is missing deterministic 'id'")
        doc_ids.append(vector_id)

    # --- Fetch existing IDs ---
    @retry(wait=wait_random_exponential(min=1, max=10), stop=stop_after_attempt(5))
    def fetch_existing():
        return pinecone_index.fetch(ids=doc_ids)

    existing = await asyncio.to_thread(fetch_existing)
    existing_ids = set(existing.get("vectors", {}).keys())

    # --- Filter only new documents ---
    to_upload = [doc for doc in documents if doc.metadata["id"] not in existing_ids]
    if not to_upload:
        logger.info("No new documents to upload. Pinecone is up-to-date.")
        return

    # --- Prepare vectors ---
    vectors = []
    for doc in to_upload:
        embedding = doc.metadata.get("embedding")
        if embedding is None:
            raise ValueError(f"Document {doc.metadata.get('id')} missing embedding for upload.")
        metadata = dict(doc.metadata)
        metadata.pop("embedding", None)
        vectors.append((doc.metadata["id"], embedding, metadata))

    # --- Batch upserts with retries ---
    @retry(wait=wait_random_exponential(min=1, max=10), stop=stop_after_attempt(5))
    def sync_upsert(batch):
        pinecone_index.upsert(batch)

    logger.info(f"Upserting {len(vectors)} vectors in batches of {batch_size}...")
    batch_tasks = [asyncio.to_thread(sync_upsert, batch) for batch in chunked(vectors, batch_size)]
    await asyncio.gather(*batch_tasks)

    logger.info("Upload to Pinecone complete.")
