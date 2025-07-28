import os
import time
import yaml
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin

# Load config
with open("ai_layer/data_ingestion/config.yaml", "r") as f:
    config = yaml.safe_load(f)["blog_scraper"]

BASE_SEARCH_URL = config["base_search_url"]
OUTPUT_DIR = config["output_dir"]
DELAY = config.get("delay_seconds", 1)
HEADERS = {"User-Agent": config.get("user_agent", "Mozilla/5.0")}

# Ensure output folder exists
os.makedirs(OUTPUT_DIR, exist_ok=True)

def get_post_links(page_num):
    url = f"{BASE_SEARCH_URL}&paged={page_num}" if page_num > 1 else BASE_SEARCH_URL
    print(f"🔍 Scraping: {url}")

    response = requests.get(url, headers=HEADERS)
    if response.status_code != 200:
        print(f"[ERROR] Failed to load page {page_num} (status: {response.status_code})")
        return []

    soup = BeautifulSoup(response.text, "html.parser")

    links = []
    for h2 in soup.find_all("h2", class_="entry-title"):
        a = h2.find("a")
        if a and a.get("href"):
            links.append(a["href"])

    return links

def extract_post_content(url):
    try:
        response = requests.get(url, headers=HEADERS)
        soup = BeautifulSoup(response.content, "html.parser")

        title_tag = soup.find("h1")
        title = title_tag.text.strip() if title_tag else "Untitled"

        content_div = soup.find("div", class_="entry-content")
        paragraphs = content_div.find_all("p") if content_div else []
        content = "\n".join(p.get_text(strip=True) for p in paragraphs)

        return title, content
    except Exception as e:
        print(f"[ERROR] Failed to extract {url}: {e}")
        return None, None

def save_post(title, content, idx):
    safe_title = "".join(c if c.isalnum() or c in " _-" else "_" for c in title[:50])
    filename = os.path.join(OUTPUT_DIR, f"{idx:03d}_{safe_title}.txt")
    with open(filename, "w", encoding="utf-8") as f:
        f.write(f"{title}\n\n{content}")

def scrape_all_pages():
    page = 1
    total_links = []

    while True:
        links = get_post_links(page)
        if not links:
            break
        total_links.extend(links)
        page += 1
        time.sleep(DELAY)

    print(f"✅ Found total {len(total_links)} posts.")

    for idx, url in enumerate(total_links):
        print(f"[{idx+1}/{len(total_links)}] Extracting: {url}")
        title, content = extract_post_content(url)
        if title and content:
            save_post(title, content, idx)

if __name__ == "__main__":
    scrape_all_pages()
