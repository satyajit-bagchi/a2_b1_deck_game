import pytest
import csv
from score_frequency import score_word, score_all, save_csv

SAMPLE_WORDS = [
    {"word": "Ausbildung", "article": "die", "part_of_speech": "noun"},
    {"word": "und",        "article": "",    "part_of_speech": "function_word"},
    {"word": "xyzqwerty",  "article": "",    "part_of_speech": "noun"},
]


# --- score_word ---

def test_score_word_returns_float():
    result = score_word("Ausbildung", "de")
    assert isinstance(result, float)


def test_score_word_common_word_high_score():
    # "und" (and) should be very common
    assert score_word("und", "de") > 5.0


def test_score_word_unknown_word_low_score():
    assert score_word("xyzqwerty", "de") < 2.0


def test_score_word_noun_uses_lowercase_for_lookup():
    # wordfreq works better with lowercase
    lower = score_word("ausbildung", "de")
    upper = score_word("Ausbildung", "de")
    assert lower == upper


def test_score_word_real_german_word_above_zero():
    assert score_word("Haus", "de") > 0.0


# --- score_all ---

def test_score_all_returns_list():
    result = score_all(SAMPLE_WORDS)
    assert isinstance(result, list) and len(result) == 3


def test_score_all_has_required_keys():
    result = score_all(SAMPLE_WORDS)
    assert set(result[0].keys()) == {"word", "frequency_score"}


def test_score_all_word_preserved():
    result = score_all(SAMPLE_WORDS)
    assert [r["word"] for r in result] == ["Ausbildung", "und", "xyzqwerty"]


def test_score_all_scores_are_floats():
    result = score_all(SAMPLE_WORDS)
    assert all(isinstance(r["frequency_score"], float) for r in result)


def test_score_all_common_word_ranked_higher():
    result = score_all(SAMPLE_WORDS)
    scores = {r["word"]: r["frequency_score"] for r in result}
    assert scores["und"] > scores["Ausbildung"] > scores["xyzqwerty"]


# --- save_csv ---

def test_save_csv_columns(tmp_path):
    rows = [{"word": "Ausbildung", "frequency_score": 3.5}]
    out = tmp_path / "frequency.csv"
    save_csv(rows, out)
    with open(out) as f:
        saved = list(csv.DictReader(f))
    assert set(saved[0].keys()) == {"word", "frequency_score"}


def test_save_csv_score_precision(tmp_path):
    rows = [{"word": "Ausbildung", "frequency_score": 3.14159}]
    out = tmp_path / "frequency.csv"
    save_csv(rows, out)
    with open(out) as f:
        saved = list(csv.DictReader(f))
    assert float(saved[0]["frequency_score"]) == pytest.approx(3.14, abs=0.01)


def test_save_csv_row_count(tmp_path):
    rows = [{"word": w["word"], "frequency_score": 3.0} for w in SAMPLE_WORDS]
    out = tmp_path / "frequency.csv"
    save_csv(rows, out)
    with open(out) as f:
        saved = list(csv.DictReader(f))
    assert len(saved) == 3
