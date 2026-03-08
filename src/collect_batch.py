"""Collect results from an already-submitted Anthropic batch.

Usage:
    python3 collect_batch.py <batch_id> <id_map.json>

id_map.json maps custom_id → word, saved by generate_hooks.py when the batch
was submitted.
"""
import csv
import json
import os
import sys
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from generate_hooks import poll_batch, collect_results, append_row, load_existing

load_dotenv()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python3 collect_batch.py <batch_id> <id_map.json>")
        sys.exit(1)

    batch_id = sys.argv[1]
    id_to_word = json.loads(Path(sys.argv[2]).read_text())
    out = Path("hooks.csv")

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    existing = load_existing(out)

    print(f"Polling {batch_id}...")
    poll_batch(batch_id, client)
    results = collect_results(batch_id, client, id_to_word=id_to_word)

    new = {w: h for w, h in results.items() if w not in existing}
    for word, hook in new.items():
        append_row({"word": word, "hook": hook}, out)

    print(f"Collected {len(new)} hooks ({len(results) - len(new)} already existed).")
