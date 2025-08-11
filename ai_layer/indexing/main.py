import logging
import argparse
import asyncio
from pathlib import Path

from data_ingestion.drive.drive_ingest import process_drive_documents
from data_ingestion.blogs.blog_scraper import scrape_all
from data_ingestion.logger import setup_logger
from chunking.chunk_data import process_chunking
from embeddings.generate_embeddings import generate_embeddings
from pinecone_storage.pinecone_uploader import upload_to_pinecone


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

    args = parser.parse_args()

    drive_config_path = Path(__file__).parent / "data_ingestion" / "config.yaml"
    chunking_config_path = Path(__file__).parent / "chunking" / "config.yaml"
    embedding_config_path = Path(__file__).parent / "embeddings" / "config.yaml"

    logger.info(f"Selected source: {args.source}")
    logger.info(f"Drive config path: {drive_config_path}")
    logger.info(f"Chunking config path: {chunking_config_path}")
    logger.info(f"Embedding config path: {embedding_config_path}")

    if not drive_config_path.exists():
        logger.error(f"Drive/blog config file not found: {drive_config_path}")
        return
    if not chunking_config_path.exists():
        logger.error(f"Chunking config file not found: {chunking_config_path}")
        return
    if not embedding_config_path.exists():
        logger.error(f"Embedding config file not found: {embedding_config_path}")
        return

    try:
        logger.info("========== PIPELINE STARTED ==========")

        if args.source in ["drive", "all"]:
            logger.info("---- Step 1: Drive Ingestion ----")
            process_drive_documents(drive_config_path)
            logger.info("Drive ingestion completed.\n")

        if args.source in ["blog", "all"]:
            logger.info("---- Step 2: Blog Scraping ----")
            await scrape_all(drive_config_path)
            logger.info("Blog scraping completed.\n")

        logger.info("---- Step 3: Chunking Documents ----")
        await process_chunking(chunking_config_path)
        logger.info("Chunking process completed.\n")

        logger.info("---- Step 4: Generating Embeddings ----")
        await generate_embeddings(embedding_config_path)
        logger.info("Embedding generation completed.\n")

        logger.info("---- Step 5: Uploading to Pinecone ----")
        await upload_to_pinecone(embedding_config_path)
        logger.info("Pinecone upload completed.\n")


        logger.info("========== PIPELINE COMPLETED SUCCESSFULLY ==========")

    except Exception as e:
        logger.exception(f"❌ Pipeline failed due to unexpected error: {e}")


if __name__ == "__main__":
    asyncio.run(main())
