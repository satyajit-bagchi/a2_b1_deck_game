import pytest
import csv
from pathlib import Path
from preview import merge_csvs, generate_preview, save_preview

# --- merge_csvs ---

def _write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def test_merge_csvs_returns_list(tmp_path):
    _write_csv(tmp_path / "wordlist.csv",   [{"word": "Ausbildung", "article": "die", "part_of_speech": "noun", "english": "education", "lektion": "9"}])
    _write_csv(tmp_path / "sentences.csv",  [{"word": "Ausbildung", "example_de": "Satz.", "example_en": "Sentence."}])
    _write_csv(tmp_path / "hooks.csv",      [{"word": "Ausbildung", "hook": "a hook"}])
    _write_csv(tmp_path / "audio.csv",      [{"word": "Ausbildung", "audio_file": "Ausbildung.mp3"}])
    _write_csv(tmp_path / "images.csv",     [{"word": "Ausbildung", "image_file": "Ausbildung.jpg"}])
    result = merge_csvs(tmp_path)
    assert isinstance(result, list) and len(result) == 1


def test_merge_csvs_has_all_fields(tmp_path):
    _write_csv(tmp_path / "wordlist.csv",   [{"word": "Ausbildung", "article": "die", "part_of_speech": "noun", "english": "education", "lektion": "9"}])
    _write_csv(tmp_path / "sentences.csv",  [{"word": "Ausbildung", "example_de": "Satz.", "example_en": "Sentence."}])
    _write_csv(tmp_path / "hooks.csv",      [{"word": "Ausbildung", "hook": "a hook"}])
    _write_csv(tmp_path / "audio.csv",      [{"word": "Ausbildung", "audio_file": "Ausbildung.mp3"}])
    _write_csv(tmp_path / "images.csv",     [{"word": "Ausbildung", "image_file": "Ausbildung.jpg"}])
    result = merge_csvs(tmp_path)
    assert set(result[0].keys()) == {"word", "article", "part_of_speech", "english", "lektion",
                                     "example_de", "example_en", "hook", "audio_file", "image_file",
                                     "frequency_score"}


def test_merge_csvs_missing_optional_files_uses_empty(tmp_path):
    """sentences/hooks/audio/images are optional — missing = empty strings."""
    _write_csv(tmp_path / "wordlist.csv", [{"word": "Ausbildung", "article": "die", "part_of_speech": "noun", "english": "education", "lektion": "9"}])
    result = merge_csvs(tmp_path)
    assert result[0]["hook"] == ""
    assert result[0]["audio_file"] == ""
    assert result[0]["image_file"] == ""


def test_merge_csvs_joins_on_word(tmp_path):
    _write_csv(tmp_path / "wordlist.csv",  [
        {"word": "Ausbildung", "article": "die", "part_of_speech": "noun", "english": "education", "lektion": "9"},
        {"word": "böse",       "article": "",    "part_of_speech": "adjective", "english": "nasty", "lektion": "9"},
    ])
    _write_csv(tmp_path / "hooks.csv", [
        {"word": "Ausbildung", "hook": "hook A"},
        {"word": "böse",       "hook": "hook B"},
    ])
    result = merge_csvs(tmp_path)
    hooks = {r["word"]: r["hook"] for r in result}
    assert hooks["Ausbildung"] == "hook A"
    assert hooks["böse"] == "hook B"


# --- generate_preview / save_preview ---

SAMPLE_ROWS = [
    {
        "word": "Ausbildung", "article": "die", "part_of_speech": "noun",
        "english": "education (training)", "lektion": "9",
        "example_de": "Die Ausbildung dauert drei Jahre.",
        "example_en": "The training lasts three years.",
        "hook": "AUS sounds like house — your house of education.",
        "audio_file": "Ausbildung.mp3",
        "image_file": "Ausbildung.jpg",
    },
    {
        "word": "böse", "article": "", "part_of_speech": "adjective",
        "english": "nasty", "lektion": "10",
        "example_de": "Der Hund ist böse.",
        "example_en": "The dog is nasty.",
        "hook": "Böse sounds like booze.",
        "audio_file": "b_se.mp3",
        "image_file": "",
    },
]


def test_returns_html_string():
    html = generate_preview(SAMPLE_ROWS)
    assert html.strip().startswith("<!DOCTYPE html>")


def test_contains_all_words():
    html = generate_preview(SAMPLE_ROWS)
    for row in SAMPLE_ROWS:
        assert row["word"] in html


def test_contains_english_translations():
    html = generate_preview(SAMPLE_ROWS)
    for row in SAMPLE_ROWS:
        assert row["english"] in html


def test_contains_example_sentences():
    html = generate_preview(SAMPLE_ROWS)
    for row in SAMPLE_ROWS:
        assert row["example_de"] in html
        assert row["example_en"] in html


def test_contains_hooks():
    html = generate_preview(SAMPLE_ROWS)
    for row in SAMPLE_ROWS:
        assert row["hook"] in html


def test_contains_audio_element():
    html = generate_preview(SAMPLE_ROWS)
    assert "<audio" in html
    assert "Ausbildung.mp3" in html


def test_contains_image_element():
    html = generate_preview(SAMPLE_ROWS)
    assert "<img" in html
    assert "Ausbildung.jpg" in html


def test_lektion_filter_options():
    html = generate_preview(SAMPLE_ROWS)
    assert "9" in html
    assert "10" in html


def test_pos_filter_options():
    html = generate_preview(SAMPLE_ROWS)
    assert "noun" in html
    assert "adjective" in html


def test_card_count_shown():
    html = generate_preview(SAMPLE_ROWS)
    assert "2" in html


def test_save_preview(tmp_path):
    out = tmp_path / "preview.html"
    save_preview(SAMPLE_ROWS, out)
    assert out.exists() and out.stat().st_size > 0
    assert "Ausbildung" in out.read_text()


def test_frequency_score_shown_on_card():
    rows = [{**SAMPLE_ROWS[0], "frequency_score": "4.5"}]
    html = generate_preview(rows)
    assert "4.5" in html


def test_frequency_slider_present():
    html = generate_preview(SAMPLE_ROWS)
    assert "freqSlider" in html


def test_merge_csvs_includes_frequency(tmp_path):
    _write_csv(tmp_path / "wordlist.csv",   [{"word": "Ausbildung", "article": "die", "part_of_speech": "noun", "english": "education", "lektion": "9"}])
    _write_csv(tmp_path / "frequency.csv",  [{"word": "Ausbildung", "frequency_score": "4.99"}])
    result = merge_csvs(tmp_path)
    assert result[0]["frequency_score"] == "4.99"
