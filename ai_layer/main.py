import logging
import argparse
import asyncio
from pathlib import Path

from data_ingestion.drive.drive_ingest import process_drive_documents
from data_ingestion.blogs.blog_scraper import scrape_all
from data_ingestion.logger import setup_logger

def main():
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
    config_path = Path(__file__).parent / "data_ingestion" / "config.yaml"

    if not config_path.exists():
        logger.error(f"Config file not found: {config_path}")
        return

    try:
        logger.info(f"Starting ingestion for source: {args.source}")

        if args.source in ["drive", "all"]:
            process_drive_documents(config_path)

        if args.source in ["blog", "all"]:
            asyncio.run(scrape_all(config_path))  # ✅ Properly run the async blog scraper

        logger.info("Ingestion process completed successfully.")

    except Exception as e:
        logger.exception(f"Unexpected error in main: {e}")

if __name__ == "__main__":
    main()
