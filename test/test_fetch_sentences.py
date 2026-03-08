import pytest
import csv
from unittest.mock import MagicMock, patch
from fetch_sentences import fetch_sentence, fetch_all, save_csv, load_existing, append_row

TATOEBA_HIT = {
    "results": [
        {
            "text": "Die Ausbildung dauert drei Jahre.",
            "translations": [[{"text": "The training lasts three years."}]],
        }
    ]
}

TATOEBA_EMPTY = {"results": []}


# --- fetch_sentence ---

def test_fetch_sentence_returns_tuple():
    with patch("fetch_sentences.requests.get") as mock:
        mock.return_value.json.return_value = TATOEBA_HIT
        mock.return_value.raise_for_status = MagicMock()
        result = fetch_sentence("Ausbildung")
    assert isinstance(result, tuple) and len(result) == 2


def test_fetch_sentence_returns_de_and_en():
    with patch("fetch_sentences.requests.get") as mock:
        mock.return_value.json.return_value = TATOEBA_HIT
        mock.return_value.raise_for_status = MagicMock()
        de, en = fetch_sentence("Ausbildung")
    assert "Ausbildung" in de
    assert len(en) > 0


def test_fetch_sentence_empty_returns_empty_strings():
    with patch("fetch_sentences.requests.get") as mock:
        mock.return_value.json.return_value = TATOEBA_EMPTY
        mock.return_value.raise_for_status = MagicMock()
        de, en = fetch_sentence("xyznonexistent")
    assert de == "" and en == ""


def test_fetch_sentence_queries_tatoeba():
    with patch("fetch_sentences.requests.get") as mock:
        mock.return_value.json.return_value = TATOEBA_EMPTY
        mock.return_value.raise_for_status = MagicMock()
        fetch_sentence("Ausbildung")
    url = mock.call_args[0][0]
    assert "tatoeba.org" in url
    assert "Ausbildung" in str(mock.call_args)


# --- fetch_all ---

WORDS = [
    {"word": "Ausbildung"},
    {"word": "aufwachsen"},
]


def test_fetch_all_returns_list_of_dicts():
    with patch("fetch_sentences.requests.get") as mock:
        mock.return_value.json.return_value = TATOEBA_EMPTY
        mock.return_value.raise_for_status = MagicMock()
        result = fetch_all(WORDS)
    assert isinstance(result, list)
    assert len(result) == 2


def test_fetch_all_has_required_keys():
    with patch("fetch_sentences.requests.get") as mock:
        mock.return_value.json.return_value = TATOEBA_EMPTY
        mock.return_value.raise_for_status = MagicMock()
        result = fetch_all(WORDS)
    assert set(result[0].keys()) == {"word", "example_de", "example_en"}


def test_fetch_all_word_is_key():
    with patch("fetch_sentences.requests.get") as mock:
        mock.return_value.json.return_value = TATOEBA_HIT
        mock.return_value.raise_for_status = MagicMock()
        result = fetch_all(WORDS)
    assert result[0]["word"] == "Ausbildung"


# --- load_existing ---

def test_load_existing_returns_dict(tmp_path):
    rows = [{"word": "Ausbildung", "example_de": "Satz.", "example_en": "Sentence."}]
    out = tmp_path / "sentences.csv"
    save_csv(rows, out)
    result = load_existing(out)
    assert isinstance(result, dict)


def test_load_existing_keyed_by_word(tmp_path):
    rows = [{"word": "Ausbildung", "example_de": "Satz.", "example_en": "Sentence."}]
    out = tmp_path / "sentences.csv"
    save_csv(rows, out)
    result = load_existing(out)
    assert result["Ausbildung"] == ("Satz.", "Sentence.")


def test_load_existing_missing_file_returns_empty(tmp_path):
    assert load_existing(tmp_path / "nonexistent.csv") == {}


# --- resume ---

def test_fetch_all_skips_existing():
    existing = {"Ausbildung": ("Satz.", "Sentence.")}
    with patch("fetch_sentences.requests.get") as mock:
        mock.return_value.json.return_value = TATOEBA_EMPTY
        mock.return_value.raise_for_status = MagicMock()
        fetch_all(WORDS, existing=existing)
    assert mock.call_count == 1  # only aufwachsen fetched


def test_fetch_all_preserves_existing_in_result():
    existing = {"Ausbildung": ("Satz.", "Sentence.")}
    with patch("fetch_sentences.requests.get") as mock:
        mock.return_value.json.return_value = TATOEBA_EMPTY
        mock.return_value.raise_for_status = MagicMock()
        result = fetch_all(WORDS, existing=existing)
    row = next(r for r in result if r["word"] == "Ausbildung")
    assert row["example_de"] == "Satz."
    assert row["example_en"] == "Sentence."


# --- threading ---

def _patch_pool(mock_pool, words, de="Satz.", en="Sentence."):
    mock_executor = MagicMock()
    mock_pool.return_value.__enter__ = MagicMock(return_value=mock_executor)
    mock_pool.return_value.__exit__ = MagicMock(return_value=False)
    futures = [MagicMock() for _ in words]
    for f, w in zip(futures, words):
        f.result.return_value = (w["word"], de, en)
    mock_executor.submit.side_effect = futures
    return futures


def test_fetch_all_uses_thread_pool():
    with patch("fetch_sentences.ThreadPoolExecutor") as mock_pool:
        futures = _patch_pool(mock_pool, WORDS)
        with patch("fetch_sentences.as_completed", return_value=futures):
            with patch("fetch_sentences.tqdm", side_effect=lambda x, **kw: x):
                fetch_all(WORDS)
    mock_pool.assert_called_once()


def test_fetch_all_max_workers_default():
    with patch("fetch_sentences.ThreadPoolExecutor") as mock_pool:
        futures = _patch_pool(mock_pool, WORDS)
        with patch("fetch_sentences.as_completed", return_value=futures):
            with patch("fetch_sentences.tqdm", side_effect=lambda x, **kw: x):
                fetch_all(WORDS)
    assert mock_pool.call_args[1]["max_workers"] >= 5


def test_fetch_all_max_workers_configurable():
    with patch("fetch_sentences.ThreadPoolExecutor") as mock_pool:
        futures = _patch_pool(mock_pool, WORDS)
        with patch("fetch_sentences.as_completed", return_value=futures):
            with patch("fetch_sentences.tqdm", side_effect=lambda x, **kw: x):
                fetch_all(WORDS, max_workers=3)
    assert mock_pool.call_args[1]["max_workers"] == 3


def test_fetch_all_preserves_order():
    with patch("fetch_sentences.requests.get") as mock:
        mock.return_value.json.return_value = TATOEBA_EMPTY
        mock.return_value.raise_for_status = MagicMock()
        result = fetch_all(WORDS)
    assert [r["word"] for r in result] == ["Ausbildung", "aufwachsen"]


# --- append_row ---

def test_append_row_creates_file_with_header(tmp_path):
    out = tmp_path / "sentences.csv"
    append_row({"word": "Ausbildung", "example_de": "Satz.", "example_en": "Sentence."}, out)
    with open(out) as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1
    assert set(rows[0].keys()) == {"word", "example_de", "example_en"}


def test_append_row_appends_without_duplicate_header(tmp_path):
    out = tmp_path / "sentences.csv"
    append_row({"word": "Ausbildung", "example_de": "S1.", "example_en": "E1."}, out)
    append_row({"word": "aufwachsen", "example_de": "S2.", "example_en": "E2."}, out)
    with open(out) as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2


def test_fetch_all_saves_incrementally(tmp_path):
    out = tmp_path / "sentences.csv"
    words = [{"word": "Ausbildung"}, {"word": "aufwachsen"}]
    with patch("fetch_sentences.requests.get") as mock:
        mock.return_value.json.return_value = TATOEBA_EMPTY
        mock.return_value.raise_for_status = MagicMock()
        with patch("fetch_sentences.append_row") as mock_append:
            fetch_all(words, out_path=out)
    assert mock_append.call_count == 2


# --- save_csv ---

def test_save_csv_writes_correct_columns(tmp_path):
    rows = [{"word": "Ausbildung", "example_de": "Satz.", "example_en": "Sentence."}]
    out = tmp_path / "sentences.csv"
    save_csv(rows, out)
    with open(out) as f:
        saved = list(csv.DictReader(f))
    assert set(saved[0].keys()) == {"word", "example_de", "example_en"}


def test_save_csv_row_count(tmp_path):
    rows = [
        {"word": "Ausbildung", "example_de": "Satz.", "example_en": "Sentence."},
        {"word": "aufwachsen", "example_de": "Satz2.", "example_en": "Sentence2."},
    ]
    out = tmp_path / "sentences.csv"
    save_csv(rows, out)
    with open(out) as f:
        saved = list(csv.DictReader(f))
    assert len(saved) == 2
