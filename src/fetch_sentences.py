import csv
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
from tqdm import tqdm

TATOEBA_URL = "https://tatoeba.org/en/api_v0/search"


def fetch_sentence(word):
    resp = requests.get(TATOEBA_URL, params={"from": "deu", "to": "eng", "query": word})
    resp.raise_for_status()
    for r in resp.json().get("results", []):
        de = r.get("text", "")
        translations = r.get("translations", [[]])
        if translations and translations[0]:
            en = translations[0][0].get("text", "")
            if de and en:
                return de, en
    return "", ""


def _worker(word):
    de, en = fetch_sentence(word)
    return word, de, en


def append_row(row, path):
    path = Path(path)
    write_header = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["word", "example_de", "example_en"])
        if write_header:
            writer.writeheader()
        writer.writerow(row)


def load_existing(path):
    if not Path(path).exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {r["word"]: (r["example_de"], r["example_en"]) for r in csv.DictReader(f)}


def fetch_all(words, existing=None, max_workers=10, out_path=None):
    existing = existing or {}
    results = {w["word"]: existing[w["word"]] for w in words if w["word"] in existing}
    to_fetch = [w for w in words if w["word"] not in existing]

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_word = {executor.submit(_worker, w["word"]): w["word"] for w in to_fetch}
        for future in tqdm(as_completed(future_to_word), total=len(to_fetch), desc="Fetching sentences", unit="word"):
            word, de, en = future.result()
            results[word] = (de, en)
            if out_path:
                append_row({"word": word, "example_de": de, "example_en": en}, out_path)

    return [{"word": w["word"], "example_de": results[w["word"]][0], "example_en": results[w["word"]][1]}
            for w in words]


def save_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["word", "example_de", "example_en"])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    with open("wordlist.csv", encoding="utf-8") as f:
        words = list(csv.DictReader(f))
    existing = load_existing(Path("sentences.csv"))
    if existing:
        print(f"Resuming — {len(existing)} done, {len(words) - len(existing)} remaining")
    out = Path("sentences.csv")
    rows = fetch_all(words, existing=existing, out_path=out)
    if not existing:
        save_csv(rows, out)
    found = sum(1 for r in rows if r["example_de"])
    print(f"Saved {found}/{len(rows)} sentences to sentences.csv")
