import json
import pytest
import csv
from unittest.mock import MagicMock, patch
from pydantic import ValidationError
from generate_hooks import generate_hook, generate_all, save_csv, load_existing, append_row, HookResponse, create_batch, poll_batch, collect_results


SAMPLE_WORDS = [
    {"word": "Ausbildung", "article": "die", "part_of_speech": "noun", "english": "education (training)"},
    {"word": "aufwachsen", "article": "", "part_of_speech": "verb", "english": "to grow up"},
    {"word": "böse", "article": "", "part_of_speech": "adjective", "english": "nasty"},
]


def _mock_client(hook_text="funny hook"):
    msg = MagicMock()
    msg.content = [MagicMock(text=json.dumps({"hook": hook_text}))]
    client = MagicMock()
    client.messages.create.return_value = msg
    return client


# --- HookResponse ---

def test_hook_response_valid():
    r = HookResponse(hook="AUS sounds like house!")
    assert r.hook == "AUS sounds like house!"


def test_hook_response_strips_whitespace():
    r = HookResponse(hook="  spaced  ")
    assert r.hook == "spaced"


def test_hook_response_rejects_empty():
    with pytest.raises(ValidationError):
        HookResponse(hook="")


def test_hook_response_rejects_whitespace_only():
    with pytest.raises(ValidationError):
        HookResponse(hook="   ")


# --- rate limit retry ---

def _rate_limit_client(fail_times, hook_text="hook"):
    """Client that raises RateLimitError `fail_times` times then succeeds."""
    from anthropic import RateLimitError
    calls = {"n": 0}
    def create(**kwargs):
        calls["n"] += 1
        if calls["n"] <= fail_times:
            raise RateLimitError("rate limited", response=MagicMock(status_code=429), body={})
        msg = MagicMock()
        msg.content = [MagicMock(text=json.dumps({"hook": hook_text}))]
        return msg
    client = MagicMock()
    client.messages.create.side_effect = create
    return client


def test_generate_hook_retries_on_rate_limit():
    client = _rate_limit_client(fail_times=2, hook_text="retry hook")
    with patch("generate_hooks.time.sleep"):
        result = generate_hook(SAMPLE_WORDS[0], client)
    assert result == "retry hook"


def test_generate_hook_sleeps_between_retries():
    client = _rate_limit_client(fail_times=1)
    with patch("generate_hooks.time.sleep") as mock_sleep:
        generate_hook(SAMPLE_WORDS[0], client)
    mock_sleep.assert_called()


def test_generate_hook_backoff_increases():
    client = _rate_limit_client(fail_times=2)
    with patch("generate_hooks.time.sleep") as mock_sleep:
        generate_hook(SAMPLE_WORDS[0], client)
    sleeps = [c[0][0] for c in mock_sleep.call_args_list]
    assert sleeps[1] > sleeps[0]


def test_generate_hook_raises_after_max_retries():
    from anthropic import RateLimitError
    client = _rate_limit_client(fail_times=10)
    with patch("generate_hooks.time.sleep"):
        with pytest.raises(RateLimitError):
            generate_hook(SAMPLE_WORDS[0], client, retries=3)


# --- generate_hook ---

def test_generate_hook_returns_string():
    result = generate_hook(SAMPLE_WORDS[0], _mock_client("AUS sounds like house!"))
    assert isinstance(result, str) and len(result) > 0


def test_generate_hook_returns_client_response():
    result = generate_hook(SAMPLE_WORDS[0], _mock_client("bizarre hook text"))
    assert result == "bizarre hook text"


def test_generate_hook_prompt_requests_json():
    client = _mock_client()
    generate_hook(SAMPLE_WORDS[0], client)
    prompt = client.messages.create.call_args[1]["messages"][0]["content"].lower()
    assert "json" in prompt


def test_generate_hook_prompt_contains_german_word():
    client = _mock_client()
    generate_hook(SAMPLE_WORDS[0], client)
    prompt = client.messages.create.call_args[1]["messages"][0]["content"]
    assert "Ausbildung" in prompt


def test_generate_hook_prompt_contains_english():
    client = _mock_client()
    generate_hook(SAMPLE_WORDS[0], client)
    prompt = client.messages.create.call_args[1]["messages"][0]["content"]
    assert "education" in prompt


def test_generate_hook_prompt_requests_brief():
    client = _mock_client()
    generate_hook(SAMPLE_WORDS[0], client)
    prompt = client.messages.create.call_args[1]["messages"][0]["content"].lower()
    assert any(w in prompt for w in ("brief", "one-line", "short", "similar-sounding"))


def test_generate_hook_prompt_asks_to_connect_to_english_sound():
    client = _mock_client()
    generate_hook(SAMPLE_WORDS[0], client)
    prompt = client.messages.create.call_args[1]["messages"][0]["content"].lower()
    assert "sound" in prompt or "english" in prompt


# --- generate_all ---

def test_generate_all_returns_list():
    with patch("generate_hooks.time.sleep"):
        result = generate_all(SAMPLE_WORDS, _mock_batch_client(), poll_interval=0)
    assert isinstance(result, list) and len(result) == 3


def test_generate_all_has_required_keys():
    with patch("generate_hooks.time.sleep"):
        result = generate_all(SAMPLE_WORDS, _mock_batch_client(), poll_interval=0)
    assert set(result[0].keys()) == {"word", "hook"}


def test_generate_all_word_preserved():
    with patch("generate_hooks.time.sleep"):
        result = generate_all(SAMPLE_WORDS, _mock_batch_client(), poll_interval=0)
    words = [r["word"] for r in result]
    assert words == ["Ausbildung", "aufwachsen", "böse"]


def test_generate_all_hook_nonempty():
    with patch("generate_hooks.time.sleep"):
        result = generate_all(SAMPLE_WORDS, _mock_batch_client("some hook"), poll_interval=0)
    assert all(r["hook"] == "some hook" for r in result)


# --- load_existing ---

def test_load_existing_returns_dict(tmp_path):
    rows = [{"word": "Ausbildung", "hook": "a hook"}]
    out = tmp_path / "hooks.csv"
    save_csv(rows, out)
    result = load_existing(out)
    assert isinstance(result, dict)


def test_load_existing_keyed_by_word(tmp_path):
    rows = [{"word": "Ausbildung", "hook": "a hook"}]
    out = tmp_path / "hooks.csv"
    save_csv(rows, out)
    assert load_existing(out)["Ausbildung"] == "a hook"


def test_load_existing_missing_file_returns_empty(tmp_path):
    assert load_existing(tmp_path / "nonexistent.csv") == {}


# --- resume ---

def test_generate_all_skips_existing():
    existing = {"Ausbildung": "cached hook"}
    remaining = [w for w in SAMPLE_WORDS if w["word"] != "Ausbildung"]
    client = _mock_batch_client(words=remaining)
    with patch("generate_hooks.time.sleep"):
        generate_all(SAMPLE_WORDS, client, existing=existing, poll_interval=0)
    requests = client.messages.batches.create.call_args[1]["requests"]
    assert len(requests) == 2  # only aufwachsen + böse


def test_generate_all_preserves_existing():
    existing = {"Ausbildung": "cached hook"}
    remaining = [w for w in SAMPLE_WORDS if w["word"] != "Ausbildung"]
    client = _mock_batch_client(words=remaining)
    with patch("generate_hooks.time.sleep"):
        result = generate_all(SAMPLE_WORDS, client, existing=existing, poll_interval=0)
    row = next(r for r in result if r["word"] == "Ausbildung")
    assert row["hook"] == "cached hook"


# --- batch API ---

def _mock_batch(status="ended", results=None):
    batch = MagicMock()
    batch.id = "batch_123"
    batch.processing_status = status
    results = results or []
    return batch


def _mock_result(word, hook):
    result = MagicMock()
    result.custom_id = word
    result.result.type = "succeeded"
    result.result.message.content = [MagicMock(text=json.dumps({"hook": hook}))]
    return result


def test_create_batch_returns_batch_id():
    client = MagicMock()
    client.messages.batches.create.return_value = _mock_batch()
    batch_id, _ = create_batch(SAMPLE_WORDS, client)
    assert batch_id == "batch_123"


def test_create_batch_sends_one_request_per_word():
    client = MagicMock()
    client.messages.batches.create.return_value = _mock_batch()
    create_batch(SAMPLE_WORDS, client)
    requests = client.messages.batches.create.call_args[1]["requests"]
    assert len(requests) == len(SAMPLE_WORDS)


def test_create_batch_id_map_covers_all_words():
    client = MagicMock()
    client.messages.batches.create.return_value = _mock_batch()
    _, id_to_word = create_batch(SAMPLE_WORDS, client)
    assert set(id_to_word.values()) == {w["word"] for w in SAMPLE_WORDS}


def test_poll_batch_returns_when_ended():
    client = MagicMock()
    client.messages.batches.retrieve.return_value = _mock_batch(status="ended")
    with patch("generate_hooks.time.sleep"):
        result = poll_batch("batch_123", client, poll_interval=0)
    assert result.processing_status == "ended"


def test_poll_batch_retries_while_in_progress():
    client = MagicMock()
    client.messages.batches.retrieve.side_effect = [
        _mock_batch(status="in_progress"),
        _mock_batch(status="in_progress"),
        _mock_batch(status="ended"),
    ]
    with patch("generate_hooks.time.sleep"):
        poll_batch("batch_123", client, poll_interval=0)
    assert client.messages.batches.retrieve.call_count == 3


def test_collect_results_returns_word_hook_dict():
    client = MagicMock()
    client.messages.batches.results.return_value = [
        _mock_result("Ausbildung", "flesh hook"),
        _mock_result("aufwachsen", "grow hook"),
    ]
    results = collect_results("batch_123", client)
    assert results["Ausbildung"] == "flesh hook"
    assert results["aufwachsen"] == "grow hook"


def test_collect_results_skips_invalid_hook():
    client = MagicMock()
    bad_result = _mock_result("Ausbildung", "")
    bad_result.result.message.content = [MagicMock(text=json.dumps({"hook": ""}))]
    client.messages.batches.results.return_value = [bad_result]
    results = collect_results("batch_123", client)
    assert "Ausbildung" not in results


def _mock_batch_client(hook="hook", words=None):
    words = words or SAMPLE_WORDS
    client = MagicMock()
    client.messages.batches.create.return_value = _mock_batch()
    client.messages.batches.retrieve.return_value = _mock_batch(status="ended")
    client.messages.batches.results.return_value = [
        _mock_result(str(i), hook) for i in range(len(words))
    ]
    return client


# --- generate_all batch integration ---

def test_generate_all_uses_batch_api():
    client = _mock_batch_client()
    with patch("generate_hooks.time.sleep"):
        generate_all(SAMPLE_WORDS, client, poll_interval=0)
    client.messages.batches.create.assert_called_once()


def test_generate_all_preserves_order():
    client = _mock_batch_client("hook")
    with patch("generate_hooks.time.sleep"):
        result = generate_all(SAMPLE_WORDS, client, poll_interval=0)
    assert [r["word"] for r in result] == ["Ausbildung", "aufwachsen", "böse"]


# --- append_row ---

def test_append_row_creates_file_with_header(tmp_path):
    out = tmp_path / "hooks.csv"
    append_row({"word": "Ausbildung", "hook": "a hook"}, out)
    with open(out) as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1
    assert set(rows[0].keys()) == {"word", "hook"}


def test_append_row_appends_without_duplicate_header(tmp_path):
    out = tmp_path / "hooks.csv"
    append_row({"word": "Ausbildung", "hook": "hook 1"}, out)
    append_row({"word": "aufwachsen", "hook": "hook 2"}, out)
    with open(out) as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2


def test_generate_all_saves_incrementally(tmp_path):
    out = tmp_path / "hooks.csv"
    client = _mock_batch_client()
    with patch("generate_hooks.time.sleep"):
        with patch("generate_hooks.append_row") as mock_append:
            generate_all(SAMPLE_WORDS, client, out_path=out, poll_interval=0)
    assert mock_append.call_count == len(SAMPLE_WORDS)


# --- save_csv ---

def test_save_csv_columns(tmp_path):
    rows = [{"word": "Ausbildung", "hook": "AUS = house of learning!"}]
    out = tmp_path / "hooks.csv"
    save_csv(rows, out)
    with open(out) as f:
        saved = list(csv.DictReader(f))
    assert set(saved[0].keys()) == {"word", "hook"}


def test_save_csv_row_count(tmp_path):
    rows = [{"word": w["word"], "hook": "hook"} for w in SAMPLE_WORDS]
    out = tmp_path / "hooks.csv"
    save_csv(rows, out)
    with open(out) as f:
        saved = list(csv.DictReader(f))
    assert len(saved) == 3
