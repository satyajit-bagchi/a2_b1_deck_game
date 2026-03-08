import csv
import re
import time
from pathlib import Path

import requests
from dotenv import load_dotenv
from tqdm import tqdm

load_dotenv()
PIXABAY_URL = "https://pixabay.com/api/"


def image_filename(word):
    safe = re.sub(r'[^\w\-]', '_', word)
    return f"{safe}.jpg"


def download_image(url, retries=5):
    for attempt in range(retries):
        resp = requests.get(url)
        try:
            resp.raise_for_status()
            return resp.content
        except requests.exceptions.HTTPError as e:
            is_rate_limited = (getattr(e.response, "status_code", None) == 429)
            if is_rate_limited and attempt < retries - 1:
                time.sleep(2 ** attempt)
            else:
                raise
    return resp.content


def fetch_image(word, english, api_key, output_dir):
    resp = requests.get(PIXABAY_URL, params={
        "key": api_key,
        "q": english,
        "image_type": "photo",
        "per_page": 3,
        "safesearch": "true",
    })
    resp.raise_for_status()
    hits = resp.json().get("hits", [])
    if not hits:
        return ""

    img_url = hits[0]["webformatURL"]
    filename = image_filename(word)
    (Path(output_dir) / filename).write_bytes(download_image(img_url))
    return filename


def load_existing(path):
    if not Path(path).exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {r["word"]: r["image_file"] for r in csv.DictReader(f)}


def fetch_all(words, api_key, output_dir, delay=0.05, existing=None):
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    existing = existing or {}
    result = []
    for w in tqdm(words, total=len(words), desc="Fetching images", unit="word"):
        word = w["word"]
        if word in existing:
            result.append({"word": word, "image_file": existing[word]})
            continue
        filename = fetch_image(word, w["english"], api_key, output_dir)
        result.append({"word": word, "image_file": filename})
        time.sleep(delay)
    return result


def save_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["word", "image_file"])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    import os
    with open("wordlist.csv", encoding="utf-8") as f:
        words = list(csv.DictReader(f))
    api_key = os.environ["PIXABAY_API_KEY"]
    images_dir = Path("images")
    existing = load_existing(Path("images.csv"))
    if existing:
        print(f"Resuming — {len(existing)} already fetched, {len(words) - len(existing)} remaining")
    rows = fetch_all(words, api_key, images_dir, existing=existing)
    save_csv(rows, Path("images.csv"))
    found = sum(1 for r in rows if r["image_file"])
    print(f"Saved {found}/{len(rows)} images to {images_dir}/ and images.csv")
