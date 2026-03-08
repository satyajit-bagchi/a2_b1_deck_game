import pytest
import csv
from pathlib import Path
from parse_pdf import parse_lesson, parse_all_lessons, save_csv

LEKTION_9 = Path("/tmp/lektion_9.pdf")

def test_returns_list_of_dicts():
    rows = parse_lesson(LEKTION_9, lektion=9)
    assert isinstance(rows, list)
    assert len(rows) > 0
    assert isinstance(rows[0], dict)

def test_required_columns():
    rows = parse_lesson(LEKTION_9, lektion=9)
    keys = set(rows[0].keys())
    assert keys == {"word", "article", "part_of_speech", "english", "lektion"}

def test_nouns_have_articles():
    rows = parse_lesson(LEKTION_9, lektion=9)
    nouns = [r for r in rows if r["part_of_speech"] == "noun"]
    assert len(nouns) > 0
    for n in nouns:
        assert n["article"] in ("der", "die", "das"), f"Bad article: {n}"

def test_non_nouns_have_no_article():
    rows = parse_lesson(LEKTION_9, lektion=9)
    non_nouns = [r for r in rows if r["part_of_speech"] != "noun"]
    for r in non_nouns:
        assert r["article"] == "", f"Non-noun has article: {r}"

def test_verbs_present():
    rows = parse_lesson(LEKTION_9, lektion=9)
    verbs = [r for r in rows if r["part_of_speech"] == "verb"]
    assert len(verbs) > 0

def test_adjectives_present():
    rows = parse_lesson(LEKTION_9, lektion=9)
    adjs = [r for r in rows if r["part_of_speech"] == "adjective"]
    assert len(adjs) > 0

def test_lektion_number_set():
    rows = parse_lesson(LEKTION_9, lektion=9)
    assert all(r["lektion"] == 9 for r in rows)

def test_no_empty_words():
    rows = parse_lesson(LEKTION_9, lektion=9)
    assert all(r["word"].strip() != "" for r in rows)

def test_no_empty_english():
    rows = parse_lesson(LEKTION_9, lektion=9)
    assert all(r["english"].strip() != "" for r in rows)

def test_no_duplicate_words():
    rows = parse_lesson(LEKTION_9, lektion=9)
    words = [r["word"] for r in rows]
    assert len(words) == len(set(words)), "Duplicate words found"

def test_known_noun():
    rows = parse_lesson(LEKTION_9, lektion=9)
    found = next((r for r in rows if r["word"] == "Ausbildung"), None)
    assert found is not None
    assert found["article"] == "die"
    assert found["part_of_speech"] == "noun"

def test_known_verb():
    rows = parse_lesson(LEKTION_9, lektion=9)
    found = next((r for r in rows if r["word"] == "aufwachsen"), None)
    assert found is not None
    assert found["part_of_speech"] == "verb"
    assert found["article"] == ""

def test_parse_all_lessons():
    pdfs = {i: Path(f"/tmp/lektion_{i}.pdf") for i in range(9, 17)}
    rows = parse_all_lessons(pdfs)
    lektions = {r["lektion"] for r in rows}
    assert lektions == set(range(9, 17))

def test_save_csv(tmp_path):
    rows = parse_lesson(LEKTION_9, lektion=9)
    out = tmp_path / "out.csv"
    save_csv(rows, out)
    with open(out) as f:
        reader = csv.DictReader(f)
        saved = list(reader)
    assert len(saved) == len(rows)
    assert set(saved[0].keys()) == {"word", "article", "part_of_speech", "english", "lektion"}
