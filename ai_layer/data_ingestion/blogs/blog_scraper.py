import asyncio
from pathlib import Path
from data_ingestion.config_loader import load_config
from data_ingestion.blogs.scraper_utils import (
    fetch_content, extract_title_and_body, save_to_file
)
from data_ingestion.logger import get_logger
import httpx
import time

logger = get_logger(__name__)

async def scrape_all(config_path: Path):
    config = load_config(config_path)
    scraper_config = config.get("blog_scraper", {})

    urls = scraper_config.get("urls", [])
    delay = scraper_config.get("delay_seconds", 1)
    user_agent = scraper_config.get("user_agent", "Mozilla/5.0")
    timeout = scraper_config.get("timeout", 10)
    retries = scraper_config.get("retries", 3)
    backoff = scraper_config.get("retry_backoff", 1)
    output_dir = Path(scraper_config.get("output_dir", "artifacts/blog"))

    if not urls:
        logger.warning("No URLs found in config. Exiting.")
        return

    headers = {"User-Agent": user_agent}

    logger.info(f"Starting to scrape {len(urls)} blog posts...")

    async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
        for idx, url in enumerate(urls):
            logger.info(f"[{idx+1}/{len(urls)}] Fetching {url}")
            html = await fetch_content(client, url, retries, backoff)
            if not html:
                logger.warning(f"[SKIPPED] No content for: {url}")
                continue

            title, content = extract_title_and_body(html)
            if not content:
                logger.warning(f"[EMPTY] No body content for: {url}")
                continue

            save_to_file(title, content, idx, output_dir)
            time.sleep(delay)

    logger.info("Completed blog scraping.")

if __name__ == "__main__":
    CONFIG_PATH = Path(__file__).parent.parent / "config.yaml"
    asyncio.run(scrape_all(CONFIG_PATH))
