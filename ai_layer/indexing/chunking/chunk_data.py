from typing import List
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.schema import Document
from chunking.logger import get_logger
from hashlib import sha256

logger = get_logger(__name__)

def chunk_documents(documents: List[Document], chunk_size: int, chunk_overlap: int) -> List[Document]:
    splitter = SentenceSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    chunks = []
    success_count = 0
    failure_docs = []

    for doc in documents:
        try:
            cleaned_metadata = {
                k: v for k, v in doc.metadata.items()
                if isinstance(v, str) and len(v) < 1000
            }
            doc.metadata = cleaned_metadata

            title = doc.metadata.get("title", "unknown")
            source_path = doc.metadata.get("source_path", "unknown")

            logger.info(f"Chunking document: {title} from {source_path}")
            doc_chunks = splitter.get_nodes_from_documents([doc])

            # --- Assign deterministic IDs ---
            for chunk in doc_chunks:
                combined = chunk.text + "|" + "|".join([str(chunk.metadata.get(k, "")) for k in sorted(chunk.metadata.keys())])
                chunk.metadata["id"] = sha256(combined.encode("utf-8")).hexdigest()
            # ---------------------------------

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

async def process_chunking(documents: List[Document], chunk_size: int, chunk_overlap: int) -> List[Document]:
    """
    Stateless chunking: receives documents and chunk params, returns chunks.
    """
    try:
        logger.info("Starting chunking process.")
        chunks = chunk_documents(documents, chunk_size, chunk_overlap)
        logger.info(f"Total chunks generated: {len(chunks)}")
        return chunks
    except Exception as e:
        logger.exception(f"Unexpected error in process_chunking: {e}")
        raise
