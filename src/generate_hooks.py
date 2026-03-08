import csv
import json
import os
import time
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, field_validator

load_dotenv()


class HookResponse(BaseModel):
    hook: str

    @field_validator("hook", mode="before")
    @classmethod
    def strip_and_require(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("hook must not be empty")
        return v


HOOK_PROMPT = """\
Give a one-line memory hook for the German word "{word}" (meaning: "{english}").

Find a similar-sounding English word or phrase and connect it. Be brief.
Example: Fleisch (meat) → "flesh"
Example: Hund (dog) → "hound"
Example: aufwachsen (to grow up) → "wax on — wax off, growing up"

Respond with ONLY a JSON object: {{"hook": "your hook here"}}"""


def generate_hook(row, client, retries=5):
    for attempt in range(retries):
        try:
            msg = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=50,
                messages=[{"role": "user", "content": HOOK_PROMPT.format(
                    word=row["word"], english=row["english"]
                )}],
            )
            data = json.loads(msg.content[0].text)
            return HookResponse(**data).hook
        except anthropic.RateLimitError:
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
            else:
                raise


def append_row(row, path):
    path = Path(path)
    write_header = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["word", "hook"])
        if write_header:
            writer.writeheader()
        writer.writerow(row)


def load_existing(path):
    if not Path(path).exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {r["word"]: r["hook"] for r in csv.DictReader(f)}


def generate_all(words, client, existing=None, out_path=None, poll_interval=60):
    existing = existing or {}
    results = {w["word"]: existing[w["word"]] for w in words if w["word"] in existing}
    to_fetch = [w for w in words if w["word"] not in existing]

    if to_fetch:
        batch_id, id_to_word = create_batch(to_fetch, client)
        Path(f"{batch_id}_id_map.json").write_text(json.dumps(id_to_word))
        print(f"Batch {batch_id} submitted ({len(to_fetch)} words). Waiting...")
        poll_batch(batch_id, client, poll_interval=poll_interval)
        batch_results = collect_results(batch_id, client, id_to_word=id_to_word)
        for word, hook in batch_results.items():
            results[word] = hook
            if out_path:
                append_row({"word": word, "hook": hook}, out_path)

    return [{"word": w["word"], "hook": results[w["word"]]} for w in words]


def save_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["word", "hook"])
        writer.writeheader()
        writer.writerows(rows)


def create_batch(words, client):
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request
    # Use index-based IDs to guarantee uniqueness regardless of word content
    id_to_word = {str(i): w["word"] for i, w in enumerate(words)}
    requests = [
        Request(
            custom_id=str(i),
            params=MessageCreateParamsNonStreaming(
                model="claude-sonnet-4-6",
                max_tokens=100,
                messages=[{"role": "user", "content": HOOK_PROMPT.format(
                    word=w["word"], english=w["english"]
                )}],
            ),
        )
        for i, w in enumerate(words)
    ]
    batch = client.messages.batches.create(requests=requests)
    return batch.id, id_to_word


def poll_batch(batch_id, client, poll_interval=60):
    while True:
        batch = client.messages.batches.retrieve(batch_id)
        if batch.processing_status == "ended":
            return batch
        time.sleep(poll_interval)


def collect_results(batch_id, client, id_to_word=None):
    results = {}
    for result in client.messages.batches.results(batch_id):
        if result.result.type == "succeeded":
            try:
                data = json.loads(result.result.message.content[0].text)
                hook = HookResponse(**data).hook
            except Exception as e:
                word = (id_to_word or {}).get(result.custom_id, result.custom_id)
                print(f"Skipping {word}: {e}")
                continue
            word = (id_to_word or {}).get(result.custom_id, result.custom_id)
            results[word] = hook
    return results


if __name__ == "__main__":
    with open("wordlist.csv", encoding="utf-8") as f:
        words = list(csv.DictReader(f))
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    existing = load_existing(Path("hooks.csv"))
    if existing:
        print(f"Resuming — {len(existing)} done, {len(words) - len(existing)} remaining")
    out = Path("hooks.csv")
    rows = generate_all(words, client, existing=existing, out_path=out)
    if not existing:
        save_csv(rows, out)
    print(f"Saved {len(rows)} hooks to hooks.csv")
