import json
from pathlib import Path
from typing import List
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.schema import Document
from chunking.utils import load_config, load_text_files, save_chunks
from chunking.logger import get_logger

logger = get_logger(__name__)

def chunk_documents(documents: List[Document], chunk_size: int, chunk_overlap: int):
    splitter = SentenceSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    chunks = []
    for doc in documents:
        try:
            chunks.extend(splitter.get_nodes_from_documents([doc]))
        except Exception as e:
            logger.exception(f"Failed to chunk document {doc.metadata.get('title', 'unknown')}: {e}")
    return chunks

async def process_chunking(config_path: Path):
    try:
        config = load_config(config_path)["chunking"]

        blog_dir = config["input_dirs"]["blog"]
        drive_dir = config["input_dirs"]["drive"]
        output_path = config["output_path"]
        chunk_size = config.get("chunk_size", 512)
        chunk_overlap = config.get("chunk_overlap", 50)

        blog_docs = load_text_files(blog_dir, source_type="blog")
        drive_docs = load_text_files(drive_dir, source_type="drive")
        all_docs = blog_docs + drive_docs
        logger.info(f"Loaded {len(all_docs)} documents.")

        chunks = chunk_documents(all_docs, chunk_size, chunk_overlap)
        logger.info(f"Generated {len(chunks)} chunks.")

        save_chunks(chunks, output_path)
        logger.info(f"Chunks saved to {output_path}")

    except Exception as e:
        logger.exception(f"Unexpected error in process_chunking: {e}")
