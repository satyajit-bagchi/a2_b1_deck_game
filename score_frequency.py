import csv
from pathlib import Path

from wordfreq import zipf_frequency


def score_word(word, lang="de"):
    return zipf_frequency(word.lower(), lang)


def score_all(words, lang="de"):
    return [{"word": w["word"], "frequency_score": score_word(w["word"], lang)}
            for w in words]


def save_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["word", "frequency_score"])
        writer.writeheader()
        for row in rows:
            writer.writerow({"word": row["word"],
                             "frequency_score": round(row["frequency_score"], 2)})


if __name__ == "__main__":
    with open("wordlist.csv", encoding="utf-8") as f:
        words = list(csv.DictReader(f))
    rows = score_all(words)
    save_csv(rows, Path("frequency.csv"))
    print(f"Scored {len(rows)} words → frequency.csv")
