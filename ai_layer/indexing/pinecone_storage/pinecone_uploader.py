import asyncio
import json
import logging
import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from llama_index.core import Document, Settings
from llama_index.embeddings.openai import OpenAIEmbedding
from llama_index.vector_stores.pinecone import PineconeVectorStore

from pinecone import Pinecone, ServerlessSpec

from embeddings.config_loader import load_config
from embeddings.logger import setup_logger

load_dotenv()
logger = logging.getLogger(__name__)

async def load_chunks(json_path: Path) -> List[Document]:
    try:
        with json_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return [Document.from_dict(chunk) for chunk in data]
    except Exception as e:
        logger.error(f"Failed to load chunks from {json_path}: {e}")
        raise

async def upload_to_pinecone(config_path: Path):
    config = load_config(config_path)
    chunks_path = Path(config["embedding"]["chunks_path"])
    model_name = config["embedding"]["model_name"]

    index_name = os.getenv("PINECONE_INDEX_NAME")
    environment = os.getenv("PINECONE_ENVIRONMENT")

    if not index_name or not environment:
        raise ValueError("Missing PINECONE_INDEX_NAME or PINECONE_ENVIRONMENT in environment variables.")

    dimension = config["pinecone"]["dimension"]
    metric = config["pinecone"]["metric"]

    documents = await load_chunks(chunks_path)

    # Set embedding model
    embed_model = OpenAIEmbedding(
        model=model_name,
        api_key=os.getenv("OPENAI_API_KEY"),
    )
    Settings.embed_model = embed_model

    # Initialize Pinecone
    pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))
    existing_indexes = [index.name for index in pc.list_indexes().indexes]

    if index_name not in existing_indexes:
        logger.info(f"Creating Pinecone index: {index_name}")
        pc.create_index(
            name=index_name,
            dimension=dimension,
            metric=metric,
            spec=ServerlessSpec(cloud="aws", region=environment)
        )

    logger.info("Connecting to Pinecone vector store...")
    vector_store = PineconeVectorStore(
        pinecone_index=pc.Index(index_name)
    )

    logger.info("Indexing documents to Pinecone...")
    from llama_index.core import VectorStoreIndex
    index = VectorStoreIndex.from_documents(
        documents,
        vector_store=vector_store
    )

    logger.info("Upload to Pinecone complete.")

if __name__ == "__main__":
    import argparse
    setup_logger()
    parser = argparse.ArgumentParser(description="Upload embeddings to Pinecone")
    parser.add_argument(
        "--config",
        type=Path,
        required=True,
        help="Path to YAML config file"
    )
    args = parser.parse_args()

    try:
        asyncio.run(upload_to_pinecone(args.config))
    except Exception as e:
        logger.exception(f"Pinecone upload failed: {e}")
