import pytest
import csv
from pathlib import Path
from unittest.mock import MagicMock, patch, call
from fetch_images import image_filename, fetch_image, fetch_all, save_csv, load_existing, download_image

SAMPLE_WORDS = [
    {"word": "Ausbildung", "english": "education"},
    {"word": "aufwachsen", "english": "to grow up"},
    {"word": "böse", "english": "nasty"},
]

PIXABAY_HIT = {
    "hits": [{"webformatURL": "https://pixabay.com/get/img.jpg"}]
}
PIXABAY_EMPTY = {"hits": []}


def _mock_get(api_response, image_bytes=b"JPEG_DATA"):
    def side_effect(url, **kwargs):
        mock = MagicMock()
        mock.raise_for_status = MagicMock()
        if "pixabay.com/api" in url:
            mock.json.return_value = api_response
        else:
            mock.content = image_bytes
        return mock
    return side_effect


# --- image_filename ---

def test_image_filename_has_extension():
    name = image_filename("Ausbildung")
    assert "." in name


def test_image_filename_contains_word():
    assert "Ausbildung" in image_filename("Ausbildung")


def test_image_filename_safe_for_filesystem():
    name = image_filename("auf/wachsen")
    assert "/" not in name


# --- fetch_image ---

def test_fetch_image_returns_filename_on_hit(tmp_path):
    with patch("fetch_images.requests.get", side_effect=_mock_get(PIXABAY_HIT)):
        result = fetch_image("Ausbildung", "education", "APIKEY", tmp_path)
    assert result == image_filename("Ausbildung")


def test_fetch_image_returns_empty_on_miss(tmp_path):
    with patch("fetch_images.requests.get", side_effect=_mock_get(PIXABAY_EMPTY)):
        result = fetch_image("Ausbildung", "education", "APIKEY", tmp_path)
    assert result == ""


def test_fetch_image_queries_pixabay(tmp_path):
    with patch("fetch_images.requests.get", side_effect=_mock_get(PIXABAY_HIT)) as mock:
        fetch_image("Ausbildung", "education", "APIKEY", tmp_path)
    api_call_url = mock.call_args_list[0][0][0]
    assert "pixabay.com/api" in api_call_url


def test_fetch_image_uses_english_as_query(tmp_path):
    with patch("fetch_images.requests.get", side_effect=_mock_get(PIXABAY_HIT)) as mock:
        fetch_image("Ausbildung", "education", "APIKEY", tmp_path)
    params = mock.call_args_list[0][1].get("params", {})
    assert "education" in str(params)


def test_fetch_image_passes_api_key(tmp_path):
    with patch("fetch_images.requests.get", side_effect=_mock_get(PIXABAY_HIT)) as mock:
        fetch_image("Ausbildung", "education", "MY_KEY", tmp_path)
    params = mock.call_args_list[0][1].get("params", {})
    assert "MY_KEY" in str(params)


def test_fetch_image_saves_file_to_output_dir(tmp_path):
    with patch("fetch_images.requests.get", side_effect=_mock_get(PIXABAY_HIT)):
        fetch_image("Ausbildung", "education", "APIKEY", tmp_path)
    expected = tmp_path / image_filename("Ausbildung")
    assert expected.exists()
    assert expected.read_bytes() == b"JPEG_DATA"


# --- fetch_all ---

def test_fetch_all_returns_list(tmp_path):
    with patch("fetch_images.requests.get", side_effect=_mock_get(PIXABAY_HIT)):
        result = fetch_all(SAMPLE_WORDS, "APIKEY", tmp_path)
    assert isinstance(result, list) and len(result) == 3


def test_fetch_all_has_required_keys(tmp_path):
    with patch("fetch_images.requests.get", side_effect=_mock_get(PIXABAY_EMPTY)):
        result = fetch_all(SAMPLE_WORDS, "APIKEY", tmp_path)
    assert set(result[0].keys()) == {"word", "image_file"}


def test_fetch_all_word_preserved(tmp_path):
    with patch("fetch_images.requests.get", side_effect=_mock_get(PIXABAY_EMPTY)):
        result = fetch_all(SAMPLE_WORDS, "APIKEY", tmp_path)
    assert [r["word"] for r in result] == ["Ausbildung", "aufwachsen", "böse"]


# --- download_image (with retry) ---

def _make_response(status_code, content=b"JPEG"):
    mock = MagicMock()
    mock.content = content
    if status_code == 429:
        from requests.exceptions import HTTPError
        mock.raise_for_status.side_effect = HTTPError(response=MagicMock(status_code=429))
    else:
        mock.raise_for_status = MagicMock()
    return mock


def test_download_image_returns_bytes_on_success(tmp_path):
    with patch("fetch_images.requests.get", return_value=_make_response(200)):
        result = download_image("https://example.com/img.jpg")
    assert result == b"JPEG"


def test_download_image_retries_on_429(tmp_path):
    responses = [_make_response(429), _make_response(429), _make_response(200)]
    with patch("fetch_images.requests.get", side_effect=responses):
        with patch("fetch_images.time.sleep"):
            result = download_image("https://example.com/img.jpg", retries=3)
    assert result == b"JPEG"


def test_download_image_sleeps_between_retries():
    responses = [_make_response(429), _make_response(200)]
    with patch("fetch_images.requests.get", side_effect=responses):
        with patch("fetch_images.time.sleep") as mock_sleep:
            download_image("https://example.com/img.jpg", retries=3)
    mock_sleep.assert_called()


def test_download_image_raises_after_max_retries():
    from requests.exceptions import HTTPError
    responses = [_make_response(429)] * 3
    with patch("fetch_images.requests.get", side_effect=responses):
        with patch("fetch_images.time.sleep"):
            with pytest.raises(HTTPError):
                download_image("https://example.com/img.jpg", retries=3)


def test_download_image_backoff_increases():
    responses = [_make_response(429), _make_response(429), _make_response(200)]
    with patch("fetch_images.requests.get", side_effect=responses):
        with patch("fetch_images.time.sleep") as mock_sleep:
            download_image("https://example.com/img.jpg", retries=3)
    sleeps = [c[0][0] for c in mock_sleep.call_args_list]
    assert sleeps[1] > sleeps[0]


# --- load_existing ---

def test_load_existing_returns_dict(tmp_path):
    rows = [{"word": "Ausbildung", "image_file": "Ausbildung.jpg"}]
    out = tmp_path / "images.csv"
    save_csv(rows, out)
    result = load_existing(out)
    assert isinstance(result, dict)


def test_load_existing_keyed_by_word(tmp_path):
    rows = [{"word": "Ausbildung", "image_file": "Ausbildung.jpg"}]
    out = tmp_path / "images.csv"
    save_csv(rows, out)
    result = load_existing(out)
    assert result["Ausbildung"] == "Ausbildung.jpg"


def test_load_existing_missing_file_returns_empty(tmp_path):
    result = load_existing(tmp_path / "nonexistent.csv")
    assert result == {}


# --- resume: fetch_all skips already-fetched words ---

def test_fetch_all_skips_existing(tmp_path):
    existing = {"Ausbildung": "Ausbildung.jpg"}
    with patch("fetch_images.requests.get", side_effect=_mock_get(PIXABAY_HIT)) as mock:
        fetch_all(SAMPLE_WORDS, "APIKEY", tmp_path, existing=existing)
    fetched_words = [c[0][0].split("q=")[-1] for c in mock.call_args_list
                     if "pixabay.com/api" in c[0][0]]
    assert not any("education" in w for w in fetched_words)


def test_fetch_all_preserves_existing_in_result(tmp_path):
    existing = {"Ausbildung": "Ausbildung.jpg"}
    with patch("fetch_images.requests.get", side_effect=_mock_get(PIXABAY_EMPTY)):
        result = fetch_all(SAMPLE_WORDS, "APIKEY", tmp_path, existing=existing)
    row = next(r for r in result if r["word"] == "Ausbildung")
    assert row["image_file"] == "Ausbildung.jpg"


def test_fetch_all_fetches_missing_words(tmp_path):
    existing = {"Ausbildung": "Ausbildung.jpg"}
    with patch("fetch_images.requests.get", side_effect=_mock_get(PIXABAY_HIT)) as mock:
        result = fetch_all(SAMPLE_WORDS, "APIKEY", tmp_path, existing=existing)
    fetched = [r["word"] for r in result if r["word"] != "Ausbildung"]
    assert "aufwachsen" in fetched
    assert "böse" in fetched


def test_fetch_all_shows_progress_bar(tmp_path):
    with patch("fetch_images.requests.get", side_effect=_mock_get(PIXABAY_EMPTY)):
        with patch("fetch_images.tqdm") as mock_tqdm:
            mock_tqdm.return_value.__iter__ = lambda self, *a: iter(SAMPLE_WORDS)
            mock_tqdm.return_value.__enter__ = lambda self: self
            mock_tqdm.return_value.__exit__ = MagicMock(return_value=False)
            fetch_all(SAMPLE_WORDS, "APIKEY", tmp_path)
    mock_tqdm.assert_called_once()


def test_fetch_all_progress_bar_shows_total(tmp_path):
    with patch("fetch_images.requests.get", side_effect=_mock_get(PIXABAY_EMPTY)):
        with patch("fetch_images.tqdm") as mock_tqdm:
            mock_tqdm.return_value.__iter__ = lambda self, *a: iter(SAMPLE_WORDS)
            mock_tqdm.return_value.__enter__ = lambda self: self
            mock_tqdm.return_value.__exit__ = MagicMock(return_value=False)
            fetch_all(SAMPLE_WORDS, "APIKEY", tmp_path)
    kwargs = mock_tqdm.call_args[1]
    assert kwargs.get("total") == len(SAMPLE_WORDS)


# --- save_csv ---

def test_save_csv_columns(tmp_path):
    rows = [{"word": "Ausbildung", "image_file": "Ausbildung.jpg"}]
    out = tmp_path / "images.csv"
    save_csv(rows, out)
    with open(out) as f:
        saved = list(csv.DictReader(f))
    assert set(saved[0].keys()) == {"word", "image_file"}


def test_save_csv_row_count(tmp_path):
    rows = [{"word": w["word"], "image_file": ""} for w in SAMPLE_WORDS]
    out = tmp_path / "images.csv"
    save_csv(rows, out)
    with open(out) as f:
        saved = list(csv.DictReader(f))
    assert len(saved) == 3
