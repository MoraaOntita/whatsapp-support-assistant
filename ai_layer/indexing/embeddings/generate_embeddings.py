import os
import asyncio
import logging
from pathlib import Path
from typing import List

from openai import OpenAI

from llama_index.core import Document
from embeddings.config_loader import load_config
from embeddings.logger import setup_logger
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

client = OpenAI()  # reads OPENAI_API_KEY from env

async def generate_embeddings(config_path: Path, documents: List[Document]) -> List[Document]:
    setup_logger()
    logger.info("Entered generate_embeddings()")

    config = load_config(config_path)
    model_name = config["embedding"]["model_name"]
    texts = [doc.text for doc in documents]

    def sync_embed(texts_batch):
        response = client.embeddings.create(
            model=model_name,
            input=texts_batch
        )
        return [item.embedding for item in response.data]

    embeddings = await asyncio.to_thread(sync_embed, texts)

    for doc, embedding in zip(documents, embeddings):
        if doc.metadata is None:
            doc.metadata = {}
        doc.metadata["embedding"] = embedding
        doc.metadata["text"] = doc.text


    logger.info("Embeddings generated and attached to documents.")
    return documents
