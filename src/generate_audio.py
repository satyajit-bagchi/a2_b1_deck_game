import asyncio
import csv
import re
from pathlib import Path

import edge_tts
from tqdm import tqdm

VOICE = "de-DE-KatjaNeural"


def audio_filename(word):
    safe = re.sub(r'[^\w\-]', '_', word)
    return f"{safe}.mp3"


def generate_audio(word, output_dir, voice=VOICE):
    filename = audio_filename(word)
    path = Path(output_dir) / filename
    communicate = edge_tts.Communicate(word, voice)
    asyncio.run(communicate.save(str(path)))
    return filename


def generate_all(words, output_dir, voice=VOICE):
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    result = []
    for w in tqdm(words, total=len(words), desc="Generating audio", unit="word"):
        filename = generate_audio(w["word"], output_dir, voice)
        result.append({"word": w["word"], "audio_file": filename})
    return result


def save_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["word", "audio_file"])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    with open("wordlist.csv", encoding="utf-8") as f:
        words = list(csv.DictReader(f))
    audio_dir = Path("audio")
    print(f"Generating audio for {len(words)} words...")
    rows = generate_all(words, audio_dir)
    save_csv(rows, Path("audio.csv"))
    print(f"Saved {len(rows)} audio files to {audio_dir}/ and audio.csv")
