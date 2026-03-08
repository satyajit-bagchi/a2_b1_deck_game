import csv
import json
from pathlib import Path
from generate_hooks import load_existing

BATCH_ID = "msgbatch_01WBx9SCTfJJawdYucrwjnHy"

with open("wordlist.csv") as f:
    words = list(csv.DictReader(f))

existing = load_existing(Path("hooks.csv"))
to_fetch = [w for w in words if w["word"] not in existing]
id_to_word = {str(i): w["word"] for i, w in enumerate(to_fetch)}

out = Path(f"{BATCH_ID}_id_map.json")
out.write_text(json.dumps(id_to_word))
print(f"Wrote map for {len(id_to_word)} words to {out}")
