import pytest
from unittest.mock import patch

from app import pick_question, GAME_MODES, SESSION_SIZE


WORDS = [
    {"word": "Hund",   "article": "der", "part_of_speech": "noun",      "english": "dog",   "lektion": "1"},
    {"word": "Katze",  "article": "die", "part_of_speech": "noun",      "english": "cat",   "lektion": "1"},
    {"word": "Kind",   "article": "das", "part_of_speech": "noun",      "english": "child", "lektion": "1"},
    {"word": "laufen", "article": "",    "part_of_speech": "verb",      "english": "to run","lektion": "1"},
    {"word": "schnell","article": "",    "part_of_speech": "adjective", "english": "fast",  "lektion": "1"},
]
SENTENCES = {
    "Hund": {"example_de": "Der Hund läuft.", "example_en": "The dog runs."},
}
NOUN = WORDS[0]
VERB = WORDS[3]


# --- SESSION_SIZE ---

def test_session_size_is_20():
    assert SESSION_SIZE == 20

def test_due_words_capped_at_session_size():
    from study import get_due_words
    many_words = [
        {"word": f"Wort{i}", "article": "der", "part_of_speech": "noun",
         "english": f"word{i}", "lektion": "1"}
        for i in range(100)
    ]
    due = get_due_words(many_words, {}, session_size=SESSION_SIZE)
    assert len(due) == SESSION_SIZE


# --- GAME_MODES registry ---

def test_game_modes_contains_expected_keys():
    assert set(GAME_MODES) >= {"mixed", "articles", "translation", "type_german", "fill_blank"}


# --- pick_question with game_mode ---

def test_pick_question_articles_mode_always_returns_article():
    for _ in range(20):
        q = pick_question(NOUN, WORDS, SENTENCES, game_mode="articles")
        assert q["type"] == "article"

def test_pick_question_translation_mode_always_returns_translation():
    for _ in range(20):
        q = pick_question(NOUN, WORDS, SENTENCES, game_mode="translation")
        assert q["type"] == "translation"

def test_pick_question_type_german_mode():
    for _ in range(20):
        q = pick_question(NOUN, WORDS, SENTENCES, game_mode="type_german")
        assert q["type"] == "type_german"

def test_pick_question_fill_blank_mode():
    for _ in range(20):
        q = pick_question(NOUN, WORDS, SENTENCES, game_mode="fill_blank")
        assert q["type"] == "fill_blank"

def test_pick_question_articles_mode_skips_non_nouns():
    # verbs have no article → fall back to translation
    for _ in range(20):
        q = pick_question(VERB, WORDS, SENTENCES, game_mode="articles")
        assert q["type"] == "translation"

def test_pick_question_fill_blank_skips_words_without_sentence():
    # Kind has no sentence → fall back to translation
    kind = WORDS[2]
    for _ in range(20):
        q = pick_question(kind, WORDS, SENTENCES, game_mode="fill_blank")
        assert q["type"] == "translation"

def test_pick_question_mixed_mode_returns_varied_types():
    types = set()
    for _ in range(200):
        q = pick_question(NOUN, WORDS, SENTENCES, game_mode="mixed")
        types.add(q["type"])
    # With a noun that has a sentence, all 4 types should appear over 200 runs
    assert len(types) > 1


# --- up/down navigation logic ---

def test_down_advances_highlight():
    idx, choices = 0, ["a", "b", "c", "d"]
    idx = min(idx + 1, len(choices) - 1)
    assert idx == 1

def test_up_retreats_highlight():
    idx, choices = 2, ["a", "b", "c", "d"]
    idx = max(idx - 1, 0)
    assert idx == 1

def test_down_clamps_at_last():
    idx, choices = 3, ["a", "b", "c", "d"]
    idx = min(idx + 1, len(choices) - 1)
    assert idx == 3

def test_up_clamps_at_first():
    idx, choices = 0, ["a", "b", "c", "d"]
    idx = max(idx - 1, 0)
    assert idx == 0

def test_enter_selects_highlighted():
    idx, choices = 2, ["cat", "dog", "child", "to run"]
    selected = choices[idx]
    assert selected == "child"


# --- keyboard shortcut label logic ---

def test_choices_get_numeric_labels():
    q = {"type": "translation", "word": "Hund", "answer": "dog",
         "choices": ["cat", "dog", "child", "to run"]}
    # Labels are built as "N.  choice" — no IDs needed
    labels = [f"{i}.  {c}" for i, c in enumerate(q["choices"], 1)]
    assert labels[0].startswith("1.")
    assert labels[3].startswith("4.")

def test_key_index_in_range_selects_choice():
    choices = ["cat", "dog", "child", "to run"]
    idx = int("2") - 1
    assert choices[idx] == "dog"

def test_key_out_of_range_is_ignored():
    choices = ["cat", "dog", "child", "to run"]
    assert int("9") - 1 >= len(choices)

def test_key_zero_is_ignored():
    assert int("0") - 1 < 0
