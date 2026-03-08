import fitz
import csv
import re
from pathlib import Path

ARTICLE_COLORS = {
    11143947: "die",
    1245785: "der",
    3175994: "das",
}

SECTION_HEADERS = {"Nomen", "Verben", "Adjektive", "Adverbien", "Funktionswörter", "Ausdrücke"}

POS_MAP = {
    "Nomen": "noun",
    "Verben": "verb",
    "Adjektive": "adjective",
    "Adverbien": "adverb",
    "Funktionswörter": "function_word",
    "Ausdrücke": "expression",
}


def _extract_noun_word(text):
    """'die Ausbildung, en' → 'Ausbildung'; 'der (1.) Band, ä -e' → 'Band'"""
    for art in ("die ", "der ", "das "):
        if text.startswith(art):
            text = text[len(art):]
            break
    text = re.sub(r'^\([^)]+\)\s*', '', text)
    return text.split(",")[0].strip()


def _extract_english_from_merged(text):
    """'er wächst auf to grow up' → 'to grow up'; '( develop' → 'to develop'"""
    m = re.search(r'\s+(to\s+.+)$', text)
    if m:
        return m.group(1)
    m = re.search(r'\(\s*(.+)$', text)
    if m:
        return "to " + m.group(1)
    return None


def _collect_spans(pdf_path):
    doc = fitz.open(str(pdf_path))
    spans = []
    for page_num, page in enumerate(doc):
        for b in page.get_text("dict")["blocks"]:
            if b["type"] != 0:
                continue
            for line in b["lines"]:
                for span in line["spans"]:
                    t = span["text"].strip()
                    if t:
                        spans.append({
                            "page": page_num,
                            "x": span["bbox"][0],
                            "y": span["bbox"][1],
                            "color": span["color"],
                            "size": round(span["size"]),
                            "text": t,
                        })
    return spans


def parse_lesson(pdf_path, lektion):
    spans = _collect_spans(pdf_path)
    rows = []
    seen = set()
    current_section = None

    i = 0
    while i < len(spans):
        s = spans[i]
        t = s["text"]

        # Main section header (size ~14)
        if s["size"] >= 13 and t in SECTION_HEADERS:
            current_section = t
            i += 1
            continue

        # Sub-section headers within Nomen (size ~11), skip
        if s["size"] >= 10 and t not in SECTION_HEADERS:
            i += 1
            continue

        if current_section is None or s["size"] != 9:
            i += 1
            continue

        if current_section == "Nomen":
            if s["color"] in ARTICLE_COLORS:
                article = ARTICLE_COLORS[s["color"]]
                word = _extract_noun_word(t)
                if i + 1 < len(spans) and spans[i + 1]["color"] == 0 and spans[i + 1]["size"] == 9:
                    english = spans[i + 1]["text"]
                    i += 2
                else:
                    i += 1
                    continue
                if word and word not in seen:
                    seen.add(word)
                    rows.append({
                        "word": word,
                        "article": article,
                        "part_of_speech": "noun",
                        "english": english,
                        "lektion": lektion,
                    })
            else:
                i += 1

        elif current_section == "Verben":
            # Collect all spans on the same (page, y) row
            page_num = s["page"]
            y = round(s["y"])
            row = []
            j = i
            while j < len(spans) and spans[j]["page"] == page_num and round(spans[j]["y"]) == y and spans[j]["size"] == 9:
                row.append(spans[j])
                j += 1
            row.sort(key=lambda s: s["x"])

            infinitive = row[0]["text"] if row else None
            english = None
            if len(row) >= 3:
                english = row[2]["text"]
            elif len(row) == 2:
                english = _extract_english_from_merged(row[1]["text"])

            if infinitive and english and infinitive not in seen:
                seen.add(infinitive)
                rows.append({
                    "word": infinitive,
                    "article": "",
                    "part_of_speech": "verb",
                    "english": english,
                    "lektion": lektion,
                })
            i = j

        else:
            # Adjektive / Adverbien / Funktionswörter / Ausdrücke
            pos = POS_MAP[current_section]
            page_num = s["page"]
            y = round(s["y"])
            row = []
            j = i
            while j < len(spans) and spans[j]["page"] == page_num and round(spans[j]["y"]) == y and spans[j]["size"] == 9:
                row.append(spans[j])
                j += 1
            row.sort(key=lambda s: s["x"])

            if len(row) >= 2:
                word = row[0]["text"]
                english = row[-1]["text"]
                if word and word not in seen:
                    seen.add(word)
                    rows.append({
                        "word": word,
                        "article": "",
                        "part_of_speech": pos,
                        "english": english,
                        "lektion": lektion,
                    })
            i = j

    return rows


def parse_all_lessons(pdfs):
    rows = []
    for lektion, path in pdfs.items():
        rows.extend(parse_lesson(path, lektion))
    return rows


def save_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["word", "article", "part_of_speech", "english", "lektion"])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    pdfs = {i: Path(f"/tmp/lektion_{i}.pdf") for i in range(9, 17)}
    rows = parse_all_lessons(pdfs)
    out = Path("wordlist.csv")
    save_csv(rows, out)
    print(f"Saved {len(rows)} words to {out}")
