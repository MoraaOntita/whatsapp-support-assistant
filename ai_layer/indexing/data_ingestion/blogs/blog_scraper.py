import asyncio
from pathlib import Path
from data_ingestion.config_loader import load_config
from data_ingestion.blogs.scraper_utils import fetch_content, extract_title_and_body
from data_ingestion.drive.drive_utils import get_drive_service, fetch_drive_files, download_file
from data_ingestion.logger import get_logger
from googleapiclient.errors import HttpError
import httpx
import time
from io import BytesIO
from googleapiclient.http import MediaIoBaseDownload

logger = get_logger(__name__)

async def scrape_all(config_path: Path):
    config = load_config(config_path)
    scraper_config = config.get("blog_scraper", {})
    drive_cfg = config.get("drive", {})

    delay = scraper_config.get("delay_seconds", 1)
    user_agent = scraper_config.get("user_agent", "Mozilla/5.0")
    timeout = scraper_config.get("timeout", 10)
    retries = scraper_config.get("retries", 3)
    backoff = scraper_config.get("retry_backoff", 1)

    # Get the blog folder ID from config (under drive.blog_articles_folder_id)
    blog_folder_id = drive_cfg.get("folders", {}).get("blog_articles_folder_id")
    if not blog_folder_id:
        logger.warning("Blog articles folder ID not found in config under drive.folders.blog_articles_folder_id")
        return []

    # Setup Drive service
    try:
        service = get_drive_service(drive_cfg["service_account_file"], drive_cfg["scopes"])
    except Exception as e:
        logger.error(f"Failed to initialize Google Drive service: {e}")
        return []

    # Fetch files in the blog folder
    try:
        files = fetch_drive_files(service, blog_folder_id)
        if not files:
            logger.warning(f"No files found in blog articles folder {blog_folder_id}")
            return []
        logger.info(f"Found {len(files)} file(s) in blog articles folder.")
    except HttpError as e:
        logger.error(f"Failed to fetch files from blog folder: {e}", exc_info=True)
        return []

    # Extract URLs from these files
    urls = []
    for file in files:
        try:
            file_id = file["id"]
            mime_type = file["mimeType"]
            file_name = file["name"]
            logger.info(f"Reading URLs from file: {file_name} ({mime_type})")

            # For Google Docs export as plain text
            if mime_type == "application/vnd.google-apps.document":
                req = service.files().export_media(fileId=file_id, mimeType="text/plain")
                fh = BytesIO()
                downloader = MediaIoBaseDownload(fh, req)
                done = False
                while not done:
                    _, done = downloader.next_chunk()
                content = fh.getvalue().decode("utf-8")

            # For plain text files
            elif mime_type == "text/plain":
                req = service.files().get_media(fileId=file_id)
                fh = BytesIO()
                downloader = MediaIoBaseDownload(fh, req)
                done = False
                while not done:
                    _, done = downloader.next_chunk()
                content = fh.getvalue().decode("utf-8")

            else:
                logger.warning(f"Skipping unsupported blog URL file type: {mime_type}")
                continue

            # Assume URLs are one per line
            file_urls = [line.strip() for line in content.splitlines() if line.strip()]
            urls.extend(file_urls)

        except Exception as e:
            logger.error(f"Failed to read URLs from {file['name']}: {e}", exc_info=True)

    if not urls:
        logger.warning("No URLs extracted from blog articles files.")
        return []

    logger.info(f"Total URLs extracted: {len(urls)}")
    headers = {"User-Agent": user_agent}
    results = []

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

            results.append({"title": title, "content": content, "url": url})
            time.sleep(delay)

    logger.info("Completed blog scraping.")
    return results


if __name__ == "__main__":
    CONFIG_PATH = Path(__file__).parent.parent / "config.yaml"
    scraped_data = asyncio.run(scrape_all(CONFIG_PATH))
    for item in scraped_data:
        print(f"Title: {item['title']}")
