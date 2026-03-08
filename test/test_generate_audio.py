import pytest
import csv
from pathlib import Path
from unittest.mock import MagicMock, AsyncMock, patch
from generate_audio import audio_filename, generate_audio, generate_all, save_csv

SAMPLE_WORDS = [
    {"word": "Ausbildung"},
    {"word": "aufwachsen"},
    {"word": "böse"},
]


# --- audio_filename ---

def test_audio_filename_returns_mp3():
    assert audio_filename("Ausbildung").endswith(".mp3")


def test_audio_filename_uses_word():
    assert "Ausbildung" in audio_filename("Ausbildung")


def test_audio_filename_safe_for_filesystem():
    name = audio_filename("auf/wachsen")
    assert "/" not in name


# --- generate_audio ---

def _mock_communicate():
    mock = MagicMock()
    mock.save = AsyncMock()
    return mock


def test_generate_audio_creates_file_entry(tmp_path):
    with patch("generate_audio.edge_tts.Communicate", return_value=_mock_communicate()):
        result = generate_audio("Ausbildung", tmp_path)
    assert result == audio_filename("Ausbildung")


def test_generate_audio_uses_german_voice(tmp_path):
    with patch("generate_audio.edge_tts.Communicate") as mock_cls:
        mock_cls.return_value = _mock_communicate()
        generate_audio("Ausbildung", tmp_path)
    voice = mock_cls.call_args[0][1]
    assert "de-DE" in voice


def test_generate_audio_saves_to_output_dir(tmp_path):
    communicate = _mock_communicate()
    with patch("generate_audio.edge_tts.Communicate", return_value=communicate):
        generate_audio("Ausbildung", tmp_path)
    saved_path = communicate.save.call_args[0][0]
    assert str(tmp_path) in str(saved_path)


def test_generate_audio_calls_save(tmp_path):
    communicate = _mock_communicate()
    with patch("generate_audio.edge_tts.Communicate", return_value=communicate):
        generate_audio("Ausbildung", tmp_path)
    communicate.save.assert_called_once()


# --- generate_all ---

def test_generate_all_returns_list(tmp_path):
    with patch("generate_audio.edge_tts.Communicate", return_value=_mock_communicate()):
        result = generate_all(SAMPLE_WORDS, tmp_path)
    assert isinstance(result, list) and len(result) == 3


def test_generate_all_has_required_keys(tmp_path):
    with patch("generate_audio.edge_tts.Communicate", return_value=_mock_communicate()):
        result = generate_all(SAMPLE_WORDS, tmp_path)
    assert set(result[0].keys()) == {"word", "audio_file"}


def test_generate_all_word_preserved(tmp_path):
    with patch("generate_audio.edge_tts.Communicate", return_value=_mock_communicate()):
        result = generate_all(SAMPLE_WORDS, tmp_path)
    assert [r["word"] for r in result] == ["Ausbildung", "aufwachsen", "böse"]


def test_generate_all_audio_file_is_mp3(tmp_path):
    with patch("generate_audio.edge_tts.Communicate", return_value=_mock_communicate()):
        result = generate_all(SAMPLE_WORDS, tmp_path)
    assert all(r["audio_file"].endswith(".mp3") for r in result)


def test_generate_all_shows_progress_bar(tmp_path):
    with patch("generate_audio.edge_tts.Communicate", return_value=_mock_communicate()):
        with patch("generate_audio.tqdm") as mock_tqdm:
            mock_tqdm.return_value.__iter__ = lambda self, *a: iter(SAMPLE_WORDS)
            mock_tqdm.return_value.__enter__ = lambda self: self
            mock_tqdm.return_value.__exit__ = MagicMock(return_value=False)
            generate_all(SAMPLE_WORDS, tmp_path)
    mock_tqdm.assert_called_once()


def test_generate_all_progress_total(tmp_path):
    with patch("generate_audio.edge_tts.Communicate", return_value=_mock_communicate()):
        with patch("generate_audio.tqdm") as mock_tqdm:
            mock_tqdm.return_value.__iter__ = lambda self, *a: iter(SAMPLE_WORDS)
            mock_tqdm.return_value.__enter__ = lambda self: self
            mock_tqdm.return_value.__exit__ = MagicMock(return_value=False)
            generate_all(SAMPLE_WORDS, tmp_path)
    assert mock_tqdm.call_args[1].get("total") == len(SAMPLE_WORDS)


# --- save_csv ---

def test_save_csv_columns(tmp_path):
    rows = [{"word": "Ausbildung", "audio_file": "Ausbildung.mp3"}]
    out = tmp_path / "audio.csv"
    save_csv(rows, out)
    with open(out) as f:
        saved = list(csv.DictReader(f))
    assert set(saved[0].keys()) == {"word", "audio_file"}


def test_save_csv_row_count(tmp_path):
    rows = [{"word": w["word"], "audio_file": audio_filename(w["word"])} for w in SAMPLE_WORDS]
    out = tmp_path / "audio.csv"
    save_csv(rows, out)
    with open(out) as f:
        saved = list(csv.DictReader(f))
    assert len(saved) == 3
