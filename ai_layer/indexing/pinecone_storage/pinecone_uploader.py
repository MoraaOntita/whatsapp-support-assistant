import asyncio
import logging
import os
from typing import List, Optional
from pathlib import Path

from dotenv import load_dotenv
from llama_index.core import Document
from pinecone import Pinecone, ServerlessSpec
import yaml

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s - %(message)s")
logger = logging.getLogger(__name__)

async def upload_to_pinecone(
    documents: List[Document],
    index_name: Optional[str] = None,
    environment: Optional[str] = None,
    metric: Optional[str] = None,
    dimension: Optional[int] = None,
):
    """
    Upload pre-embedded Document objects to Pinecone index.
    Loads dimension and metric from config.yaml if not provided.
    Creates index if it doesn't exist.
    """
    if not documents:
        raise ValueError("No documents provided for upload.")

    index_name = index_name or os.getenv("PINECONE_INDEX_NAME")
    environment = environment or os.getenv("PINECONE_ENVIRONMENT")
    api_key = os.getenv("PINECONE_API_KEY")

    if not api_key:
        raise ValueError("Missing Pinecone API key (PINECONE_API_KEY).")
    if not index_name or not environment:
        raise ValueError("Missing index_name or environment. Provide via arguments or .env file.")

    if dimension is None or metric is None:
        config_path = Path(__file__).parent.parent / "embeddings" / "config.yaml"
        with config_path.open("r") as f:
            config = yaml.safe_load(f)
        dimension = dimension or config.get("pinecone", {}).get("dimension")
        metric = metric or config.get("pinecone", {}).get("metric", "cosine")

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
        await asyncio.sleep(5)

    logger.info(f"Connecting to Pinecone index '{index_name}'...")
    pinecone_index = pc.Index(index_name)

    # --- Collect stable IDs ---
    doc_ids = []
    for i, doc in enumerate(documents):
        vector_id = doc.metadata.get("id")
        if not vector_id:
            raise ValueError(f"Document {i} is missing deterministic 'id'")
        doc_ids.append(vector_id)

    # --- Fetch existing IDs ---
    existing = await asyncio.to_thread(pinecone_index.fetch, ids=doc_ids)
    existing_ids = set(existing.get("vectors", {}).keys())

    # --- Filter only new documents ---
    to_upload = [doc for doc in documents if doc.metadata["id"] not in existing_ids]

    if not to_upload:
        logger.info("No new documents to upload. Pinecone is up-to-date.")
        return

    vectors = []
    for doc in to_upload:
        embedding = doc.metadata.get("embedding")
        if embedding is None:
            raise ValueError(f"Document {doc.metadata.get('id')} missing embedding for upload.")

        metadata = dict(doc.metadata)  # shallow copy
        metadata.pop("embedding", None)

        vector_id = doc.metadata["id"]  # <-- use deterministic/stable ID
        vectors.append((vector_id, embedding, metadata))


    logger.info(f"Upserting {len(vectors)} vectors to Pinecone index '{index_name}'...")
    await asyncio.to_thread(pinecone_index.upsert, vectors)

    logger.info("Upload to Pinecone complete.")
