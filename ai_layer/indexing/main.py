import logging
import argparse
import asyncio
from pathlib import Path

from data_ingestion.logger import setup_logger
from data_ingestion.drive.drive_ingest import process_drive_documents
from data_ingestion.blogs.blog_scraper import scrape_all
from chunking.chunk_data import process_chunking
from llama_index.core.schema import Document
from embeddings.generate_embeddings import generate_embeddings
from pinecone_storage.pinecone_uploader import upload_to_pinecone
from embeddings.config_loader import load_config

async def main():
    setup_logger()
    logger = logging.getLogger(__name__)

    parser = argparse.ArgumentParser(description="AI Layer Orchestrator")
    parser.add_argument(
        "--source",
        type=str,
        choices=["drive", "blog", "all"],
        default="all",
        help="Specify data source to process",
    )
    parser.add_argument(
        "--config-dir",
        type=str,
        required=True,
        help="Base directory path where all module configs live",
    )

    args = parser.parse_args()
    base_config_dir = Path(args.config_dir)

    drive_config_path = base_config_dir / "data_ingestion" / "config.yaml"
    blog_config_path = base_config_dir / "data_ingestion" / "config.yaml"
    chunking_config_path = base_config_dir / "chunking" / "config.yaml"
    embedding_config_path = base_config_dir / "embeddings" / "config.yaml"

    logger.info(f"Selected source: {args.source}")

    try:
        logger.info("========== PIPELINE STARTED ==========")

        all_documents = []

        if args.source in ["drive", "all"]:
            logger.info("---- Step 1: Drive Ingestion ----")
            drive_docs = process_drive_documents(drive_config_path)
            logger.info(f"Drive ingestion completed: {len(drive_docs)} docs.")
            all_documents.extend(drive_docs)

        if args.source in ["blog", "all"]:
            logger.info("---- Step 2: Blog Scraping ----")
            blog_docs_data = await scrape_all(blog_config_path)
            blog_docs = [
                Document(text=doc["content"], metadata={"title": doc.get("title"), "url": doc.get("url")})
                for doc in blog_docs_data
            ]
            logger.info(f"Blog scraping completed: {len(blog_docs)} docs.")
            all_documents.extend(blog_docs)

        logger.info("---- Step 3: Chunking Documents ----")
        chunking_cfg = load_config(chunking_config_path)["chunking"]
        chunk_size = chunking_cfg.get("chunk_size", 512)
        chunk_overlap = chunking_cfg.get("chunk_overlap", 50)

        # Ensure all are Document objects
        all_documents_objs = []
        for doc in all_documents:
            if isinstance(doc, Document):
                all_documents_objs.append(doc)
            else:
                metadata = {}
                if "title" in doc:
                    metadata["title"] = doc.get("title")
                if "url" in doc:
                    metadata["url"] = doc.get("url")
                if "file_name" in doc:
                    metadata["file_name"] = doc.get("file_name")

                all_documents_objs.append(Document(text=doc["content"], metadata=metadata))

        chunks = await process_chunking(all_documents_objs, chunk_size, chunk_overlap)
        logger.info(f"Chunking process completed: {len(chunks)} chunks.")

        logger.info("---- Step 4: Generating Embeddings ----")
        # Generate embeddings and get back docs with embeddings attached in metadata["embedding"]
        embedded_chunks = await generate_embeddings(embedding_config_path, chunks)
        logger.info("Embedding generation completed.\n")

        logger.info("---- Step 5: Uploading to Pinecone ----")
        # Load config for Pinecone upload params
        embedding_cfg = load_config(embedding_config_path)["embedding"]
        await upload_to_pinecone(
            documents=embedded_chunks,
            dimension=embedding_cfg.get("dimension"),
            metric=embedding_cfg.get("metric"),
            index_name=embedding_cfg.get("pinecone_index"),
            environment=embedding_cfg.get("pinecone_environment"),
        )
        logger.info("Pinecone upload completed.\n")

        logger.info("========== PIPELINE COMPLETED SUCCESSFULLY ==========")

    except Exception as e:
        logger.exception(f" Pipeline failed due to unexpected error: {e}")

if __name__ == "__main__":
    asyncio.run(main())
