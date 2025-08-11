import httpx
from bs4 import BeautifulSoup
from pathlib import Path
import asyncio
import re
from data_ingestion.logger import get_logger

logger = get_logger(__name__)

def sanitize_title(title: str) -> str:
    return re.sub(r'[^a-zA-Z0-9_\- ]', '_', title.strip())[:50].strip()

async def fetch_content(client: httpx.AsyncClient, url: str, retries: int, backoff: float) -> str:
    for attempt in range(retries):
        try:
            response = await client.get(url)
            response.raise_for_status()
            return response.text
        except Exception as e:
            logger.warning(f"[{attempt+1}/{retries}] Retry failed for {url}: {e}")
            await asyncio.sleep(backoff * (2 ** attempt))
    logger.error(f"[FAILED] All retries exhausted for {url}")
    return ""

def extract_title_and_body(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")

    title_tag = soup.find("h1")
    title = title_tag.get_text(strip=True) if title_tag else "Untitled"

    content_div = soup.find("div", class_="entry-content")
    if not content_div:
        return title, ""

    paragraphs = content_div.find_all("p")
    content = "\n".join(p.get_text(strip=True) for p in paragraphs)
    return title, content

def save_to_file(title: str, content: str, index: int, output_dir: Path):
    output_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{index:03d}_{sanitize_title(title)}.txt"
    path = output_dir / filename

    try:
        with path.open("w", encoding="utf-8") as f:
            f.write(f"{title}\n\n{content}")
        logger.info(f"Saved: {path}")
    except Exception as e:
        logger.error(f"[ERROR] Failed to write {path}: {e}")
