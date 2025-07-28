import os
import time
import yaml
import requests
from bs4 import BeautifulSoup

# Load config
with open("ai_layer/data_ingestion/config.yaml", "r") as f:
    config = yaml.safe_load(f)["blog_scraper"]

URLS = config["urls"]
OUTPUT_DIR = config["output_dir"]
DELAY = config.get("delay_seconds", 1)
HEADERS = {"User-Agent": config.get("user_agent", "Mozilla/5.0")}

# Ensure output folder exists
os.makedirs(OUTPUT_DIR, exist_ok=True)

def extract_post_content(url):
    """Extracts title and content from a single blog post URL."""
    try:
        response = requests.get(url, headers=HEADERS)
        if response.status_code != 200:
            print(f"[ERROR] Failed to fetch {url} (status: {response.status_code})")
            return None, None

        soup = BeautifulSoup(response.content, "html.parser")

        title_tag = soup.find("h1")
        title = title_tag.get_text(strip=True) if title_tag else "Untitled"

        content_div = soup.find("div", class_="entry-content")
        paragraphs = content_div.find_all("p") if content_div else []
        content = "\n".join(p.get_text(strip=True) for p in paragraphs)

        return title, content
    except Exception as e:
        print(f"[ERROR] Failed to extract {url}: {e}")
        return None, None

def save_post(title, content, idx):
    """Saves the post title and content to a .txt file."""
    safe_title = "".join(c if c.isalnum() or c in " _-" else "_" for c in title[:50]).strip()
    filename = os.path.join(OUTPUT_DIR, f"{idx:03d}_{safe_title}.txt")

    try:
        with open(filename, "w", encoding="utf-8") as f:
            f.write(f"{title}\n\n{content}")
        print(f"💾 Saved: {filename}")
    except Exception as e:
        print(f"[ERROR] Failed to save {filename}: {e}")

def scrape_from_config_urls():
    """Scrapes all URLs specified in the config and saves the posts."""
    print(f"🚀 Starting to scrape {len(URLS)} blog posts...")

    for idx, url in enumerate(URLS):
        print(f"[{idx+1}/{len(URLS)}] Scraping: {url}")
        title, content = extract_post_content(url)
        if title and content:
            save_post(title, content, idx)
        else:
            print(f"[SKIPPED] Could not extract content from: {url}")
        time.sleep(DELAY)

    print(f"✅ Completed scraping and saving blog posts.")

if __name__ == "__main__":
    scrape_from_config_urls()
