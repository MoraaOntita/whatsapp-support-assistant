import asyncio
import json
import os
import logging
from pathlib import Path
from typing import List

from llama_index.core import VectorStoreIndex, Settings, StorageContext, Document
from llama_index.embeddings.openai import OpenAIEmbedding

from embeddings.config_loader import load_config
from embeddings.logger import setup_logger

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

async def load_chunks(json_path: Path) -> List[Document]:
    """
    Load pre-chunked documents from a JSON file.
    """
    try:
        with json_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return [Document.from_dict(chunk) for chunk in data]
    except Exception as e:
        logger.error(f"Failed to load chunks from {json_path}: {e}")
        raise

async def generate_embeddings(config_path: Path) -> None:
    setup_logger()  # ← Add this line

    logger = logging.getLogger(__name__)
    logger.info("Entered generate_embeddings()")

    config = load_config(config_path)
    chunks_path = Path(config["embedding"]["chunks_path"])
    persist_dir = Path(config["embedding"]["persist_dir"])
    model_name = config["embedding"]["model_name"]

    logger.info("Loading document chunks...")
    documents = await load_chunks(chunks_path)

    logger.info(f"Loading embedding model: {model_name}")
    embed_model = OpenAIEmbedding(
        model=model_name,
        api_key=os.getenv("OPENAI_API_KEY")
    )
    Settings.embed_model = embed_model

    logger.info("Building vector index...")
    index = VectorStoreIndex.from_documents(documents)

    logger.info(f"Persisting index to {persist_dir}")
    persist_dir.mkdir(parents=True, exist_ok=True)
    index.storage_context.persist(persist_dir=str(persist_dir))

    logger.info("Embeddings generation complete.")

if __name__ == "__main__":
    import argparse
    setup_logger()
    parser = argparse.ArgumentParser(description="Generate vector embeddings from preprocessed chunks")
    parser.add_argument(
        "--config", 
        type=Path, 
        required=True, 
        help="Path to YAML config file"
    )
    args = parser.parse_args()

    try:
        asyncio.run(generate_embeddings(args.config))
    except Exception as e:
        logger.exception(f"Embedding generation failed: {e}")
