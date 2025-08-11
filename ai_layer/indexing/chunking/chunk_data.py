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
    success_count = 0
    failure_docs = []

    for doc in documents:
        try:
            # Strip large fields from metadata
            cleaned_metadata = {
                k: v for k, v in doc.metadata.items()
                if isinstance(v, str) and len(v) < 1000
            }
            doc.metadata = cleaned_metadata

            title = doc.metadata.get("title", "unknown")
            source_path = doc.metadata.get("source_path", "unknown")

            logger.info(f"Chunking document: {title} from {source_path}")
            doc_chunks = splitter.get_nodes_from_documents([doc])

            logger.info(f"→ {len(doc_chunks)} chunks generated for: {title}")
            chunks.extend(doc_chunks)
            success_count += 1

        except Exception as e:
            logger.exception(f"Failed to chunk document {doc.metadata.get('title', 'unknown')}: {e}")
            failure_docs.append(doc.metadata.get("source_path", "unknown"))

    logger.info(f"Successfully chunked {success_count} out of {len(documents)} document(s).")

    if failure_docs:
        logger.error(f"{len(failure_docs)} document(s) failed during chunking:")
        for path in failure_docs:
            logger.error(f" - {path}")
        raise RuntimeError(f"Chunking failed for {len(failure_docs)} document(s). See logs for details.")

    return chunks

async def process_chunking(config_path: Path):
    try:
        logger.info("Starting chunking process.")
        config = load_config(config_path)["chunking"]

        blog_dir = config["input_dirs"]["blog"]
        drive_dir = config["input_dirs"]["drive"]
        output_path = config["output_path"]
        chunk_size = config.get("chunk_size", 512)
        chunk_overlap = config.get("chunk_overlap", 50)

        blog_docs = load_text_files(blog_dir, source_type="blog")
        logger.info(f"Loaded {len(blog_docs)} blog document(s) from {blog_dir}")

        drive_docs = load_text_files(drive_dir, source_type="drive")
        logger.info(f"Loaded {len(drive_docs)} drive document(s) from {drive_dir}")

        all_docs = blog_docs + drive_docs
        logger.info(f"Total documents loaded: {len(all_docs)}")

        chunks = chunk_documents(all_docs, chunk_size, chunk_overlap)
        logger.info(f"Total chunks generated: {len(chunks)}")

        save_chunks(chunks, output_path)
        logger.info(f"Chunks saved to {output_path}")

    except Exception as e:
        logger.exception(f"Unexpected error in process_chunking: {e}")
