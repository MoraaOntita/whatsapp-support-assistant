import logging
import argparse
import asyncio
from pathlib import Path

from data_ingestion.drive.drive_ingest import process_drive_documents
from data_ingestion.blogs.blog_scraper import scrape_all
from data_ingestion.logger import setup_logger
from chunking.chunk_data import process_chunking
from embeddings.generate_embeddings import generate_embeddings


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
        logger.info(f"Starting ingestion for source: {args.source}")

        if args.source in ["drive", "all"]:
            process_drive_documents(drive_config_path)

        if args.source in ["blog", "all"]:
            await scrape_all(drive_config_path)

        logger.info("Starting chunking process...")
        await process_chunking(chunking_config_path)

        logger.info("Starting embedding process...")
        await generate_embeddings(embedding_config_path)

        logger.info("Pipeline completed successfully.")

    except Exception as e:
        logger.exception(f"Unexpected error in main: {e}")


if __name__ == "__main__":
    asyncio.run(main())
