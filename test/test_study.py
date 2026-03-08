import pytest
import json
import csv
import tempfile
import os
from unittest.mock import patch

# These will all fail until study.py exists
from study import (
    load_words,
    load_sentences,
    load_hooks,
    load_progress,
    save_progress,
    make_article_question,
    make_translation_question,
    make_type_german_question,
    make_fill_blank_question,
    make_study_card,
    check_answer,
    update_progress,
    calc_points,
    get_due_words,
    get_lektions,
    filter_by_lektion,
    load_highscore,
    save_highscore,
)

SAMPLE_SENTENCES = {
    "Hund": {"example_de": "Der Hund läuft schnell.", "example_en": "The dog runs fast."},
    "Katze": {"example_de": "Die Katze schläft.", "example_en": "The cat is sleeping."},
}

SAMPLE_WORDS = [
    {"word": "Hund", "article": "der", "part_of_speech": "noun", "english": "dog", "lektion": "1"},
    {"word": "Katze", "article": "die", "part_of_speech": "noun", "english": "cat", "lektion": "1"},
    {"word": "Kind", "article": "das", "part_of_speech": "noun", "english": "child", "lektion": "1"},
    {"word": "laufen", "article": "", "part_of_speech": "verb", "english": "to run", "lektion": "1"},
    {"word": "schnell", "article": "", "part_of_speech": "adjective", "english": "fast", "lektion": "1"},
]


# --- load_words ---

def test_load_words_returns_list_of_dicts(tmp_path):
    f = tmp_path / "words.csv"
    f.write_text("word,article,part_of_speech,english,lektion\nHund,der,noun,dog,1\n")
    words = load_words(str(f))
    assert len(words) == 1
    assert words[0]["word"] == "Hund"
    assert words[0]["article"] == "der"

def test_load_words_skips_header(tmp_path):
    f = tmp_path / "words.csv"
    f.write_text("word,article,part_of_speech,english,lektion\nHund,der,noun,dog,1\nKatze,die,noun,cat,1\n")
    words = load_words(str(f))
    assert len(words) == 2


# --- load_progress / save_progress ---

def test_load_progress_returns_empty_dict_when_file_missing(tmp_path):
    p = load_progress(str(tmp_path / "nope.json"))
    assert p == {}

def test_save_and_load_progress(tmp_path):
    path = str(tmp_path / "progress.json")
    data = {"Hund": {"attempts": 3, "correct": 2, "streak": 1, "last_seen": "2026-03-08"}}
    save_progress(data, path)
    loaded = load_progress(path)
    assert loaded == data


# --- make_article_question ---

def test_article_question_structure():
    word = {"word": "Hund", "article": "der", "part_of_speech": "noun", "english": "dog"}
    q = make_article_question(word)
    assert q["type"] == "article"
    assert q["word"] == "Hund"
    assert q["answer"] == "der"
    assert set(q["choices"]) == {"der", "die", "das"}

def test_article_question_only_for_nouns():
    verb = {"word": "laufen", "article": "", "part_of_speech": "verb", "english": "to run"}
    with pytest.raises(ValueError):
        make_article_question(verb)


# --- make_translation_question ---

def test_translation_question_structure():
    word = SAMPLE_WORDS[0]
    q = make_translation_question(word, SAMPLE_WORDS)
    assert q["type"] == "translation"
    assert q["word"] == "Hund"
    assert q["answer"] == "dog"
    assert len(q["choices"]) == 4
    assert "dog" in q["choices"]

def test_translation_question_has_unique_choices():
    word = SAMPLE_WORDS[0]
    q = make_translation_question(word, SAMPLE_WORDS)
    assert len(q["choices"]) == len(set(q["choices"]))

def test_translation_question_wrong_choices_not_correct_answer():
    word = SAMPLE_WORDS[0]
    q = make_translation_question(word, SAMPLE_WORDS)
    wrong = [c for c in q["choices"] if c != q["answer"]]
    assert len(wrong) == 3
    for w in wrong:
        assert w != "dog"


# --- load_hooks ---

def test_load_hooks_returns_dict_keyed_by_word(tmp_path):
    f = tmp_path / "hooks.csv"
    f.write_text("word,hook\nHund,Hund sounds like hound!\n")
    h = load_hooks(str(f))
    assert h["Hund"] == "Hund sounds like hound!"

def test_load_hooks_missing_word_returns_empty_string(tmp_path):
    f = tmp_path / "hooks.csv"
    f.write_text("word,hook\nHund,some hook\n")
    h = load_hooks(str(f))
    assert h.get("Katze", "") == ""


# --- make_study_card ---

def test_study_card_structure():
    word = SAMPLE_WORDS[0]
    card = make_study_card(word, SAMPLE_SENTENCES, {"Hund": "Sounds like hound!"})
    assert card["word"] == "Hund"
    assert card["article"] == "der"
    assert card["english"] == "dog"
    assert card["sentence_de"] == "Der Hund läuft schnell."
    assert card["sentence_en"] == "The dog runs fast."
    assert card["hook"] == "Sounds like hound!"

def test_study_card_no_sentence():
    word = SAMPLE_WORDS[2]  # Kind — not in SAMPLE_SENTENCES
    card = make_study_card(word, SAMPLE_SENTENCES, {})
    assert card["sentence_de"] == ""
    assert card["sentence_en"] == ""

def test_study_card_no_hook():
    word = SAMPLE_WORDS[0]
    card = make_study_card(word, SAMPLE_SENTENCES, {})
    assert card["hook"] == ""


# --- get_due_words shuffle ---

def test_get_due_words_shuffle_returns_same_words():
    due = get_due_words(SAMPLE_WORDS, {}, shuffle=True)
    assert set(w["word"] for w in due) == set(w["word"] for w in SAMPLE_WORDS)

def test_get_due_words_no_shuffle_is_deterministic():
    due1 = get_due_words(SAMPLE_WORDS, {}, shuffle=False)
    due2 = get_due_words(SAMPLE_WORDS, {}, shuffle=False)
    assert [w["word"] for w in due1] == [w["word"] for w in due2]


# --- get_lektions ---

LEKTION_WORDS = [
    {"word": "Hund",   "article": "der", "part_of_speech": "noun", "english": "dog",   "lektion": "9"},
    {"word": "Katze",  "article": "die", "part_of_speech": "noun", "english": "cat",   "lektion": "9"},
    {"word": "laufen", "article": "",    "part_of_speech": "verb", "english": "to run","lektion": "10"},
    {"word": "schnell","article": "",    "part_of_speech": "adjective","english": "fast","lektion": "10"},
    {"word": "Baum",   "article": "der", "part_of_speech": "noun", "english": "tree",  "lektion": "bad data"},
]

def test_get_lektions_returns_sorted_numeric_lektions():
    lektions = get_lektions(LEKTION_WORDS)
    assert lektions == ["9", "10"]

def test_get_lektions_excludes_non_numeric():
    lektions = get_lektions(LEKTION_WORDS)
    assert "bad data" not in lektions


# --- filter_by_lektion ---

def test_filter_by_lektion_returns_matching_words():
    words = filter_by_lektion(LEKTION_WORDS, "9")
    assert len(words) == 2
    assert all(w["lektion"] == "9" for w in words)

def test_filter_by_lektion_all_returns_only_valid_lektions():
    words = filter_by_lektion(LEKTION_WORDS, "all")
    assert len(words) == 4  # excludes "bad data" row
    assert all(w["lektion"].isdigit() for w in words)


# --- load_sentences ---

def test_load_sentences_returns_dict_keyed_by_word(tmp_path):
    f = tmp_path / "sentences.csv"
    f.write_text("word,example_de,example_en\nHund,Der Hund läuft.,The dog runs.\n")
    s = load_sentences(str(f))
    assert "Hund" in s
    assert s["Hund"]["example_de"] == "Der Hund läuft."
    assert s["Hund"]["example_en"] == "The dog runs."


# --- make_type_german_question ---

def test_type_german_question_structure():
    word = SAMPLE_WORDS[0]
    q = make_type_german_question(word)
    assert q["type"] == "type_german"
    assert q["prompt"] == "dog"
    assert q["answer"] == "Hund"
    assert "choices" not in q

def test_type_german_noun_prompt_includes_article():
    word = SAMPLE_WORDS[0]  # Hund, der
    q = make_type_german_question(word)
    assert q["hint"] == "der ___"

def test_type_german_non_noun_has_no_article_hint():
    verb = SAMPLE_WORDS[3]  # laufen
    q = make_type_german_question(verb)
    assert q["hint"] == ""


# --- make_fill_blank_question ---

def test_fill_blank_question_structure():
    word = SAMPLE_WORDS[0]
    q = make_fill_blank_question(word, SAMPLE_SENTENCES)
    assert q["type"] == "fill_blank"
    assert "___" in q["prompt"]
    assert q["answer"] == "Hund"
    assert q["translation"] == "The dog runs fast."

def test_fill_blank_blanks_the_word():
    word = SAMPLE_WORDS[0]
    q = make_fill_blank_question(word, SAMPLE_SENTENCES)
    assert "Hund" not in q["prompt"]

def test_fill_blank_raises_when_no_sentence():
    word = SAMPLE_WORDS[2]  # Kind — not in SAMPLE_SENTENCES
    with pytest.raises(ValueError):
        make_fill_blank_question(word, SAMPLE_SENTENCES)


# --- check_answer ---

def test_check_answer_correct():
    q = {"answer": "der"}
    assert check_answer(q, "der") is True

def test_check_answer_wrong():
    q = {"answer": "der"}
    assert check_answer(q, "die") is False

def test_check_answer_case_insensitive():
    q = {"answer": "der"}
    assert check_answer(q, "DER") is True


# --- calc_points ---

def test_points_correct_no_streak():
    assert calc_points(correct=True, streak=0) == 10

def test_points_wrong():
    assert calc_points(correct=False, streak=0) == -3

def test_points_no_bonus_below_3():
    assert calc_points(correct=True, streak=2) == 10

def test_points_streak_bonus_tier1():   # 3–4
    assert calc_points(correct=True, streak=3) == 15

def test_points_streak_bonus_tier2():   # 5–9
    assert calc_points(correct=True, streak=5) == 20

def test_points_streak_bonus_tier3():   # 10+
    assert calc_points(correct=True, streak=10) == 30

def test_points_wrong_resets_but_no_negative_multiplier():
    assert calc_points(correct=False, streak=10) == -3


# --- highscore ---

def test_load_highscore_returns_zero_when_missing(tmp_path):
    assert load_highscore(str(tmp_path / "hs.json")) == 0

def test_save_and_load_highscore(tmp_path):
    path = str(tmp_path / "hs.json")
    save_highscore(250, path)
    assert load_highscore(path) == 250

def test_highscore_not_overwritten_by_lower_score(tmp_path):
    path = str(tmp_path / "hs.json")
    save_highscore(300, path)
    save_highscore(100, path)
    assert load_highscore(path) == 300


# --- update_progress ---

def test_update_progress_new_word_correct():
    progress = {}
    update_progress(progress, "Hund", correct=True)
    assert progress["Hund"]["attempts"] == 1
    assert progress["Hund"]["correct"] == 1
    assert progress["Hund"]["streak"] == 1

def test_update_progress_new_word_wrong():
    progress = {}
    update_progress(progress, "Hund", correct=False)
    assert progress["Hund"]["attempts"] == 1
    assert progress["Hund"]["correct"] == 0
    assert progress["Hund"]["streak"] == 0

def test_update_progress_streak_resets_on_wrong():
    progress = {"Hund": {"attempts": 4, "correct": 4, "streak": 4, "last_seen": "2026-03-07"}}
    update_progress(progress, "Hund", correct=False)
    assert progress["Hund"]["streak"] == 0

def test_update_progress_increments_existing():
    progress = {"Hund": {"attempts": 2, "correct": 1, "streak": 1, "last_seen": "2026-03-07"}}
    update_progress(progress, "Hund", correct=True)
    assert progress["Hund"]["attempts"] == 3
    assert progress["Hund"]["correct"] == 2
    assert progress["Hund"]["streak"] == 2


# --- get_due_words ---

def test_get_due_words_new_words_included():
    progress = {}
    due = get_due_words(SAMPLE_WORDS, progress, today="2026-03-08")
    assert len(due) == len(SAMPLE_WORDS)

def test_get_due_words_weak_words_first():
    progress = {
        "Hund": {"attempts": 10, "correct": 2, "streak": 0, "last_seen": "2026-03-08"},
        "Katze": {"attempts": 10, "correct": 9, "streak": 5, "last_seen": "2026-03-08"},
    }
    due = get_due_words(SAMPLE_WORDS, progress, today="2026-03-08")
    words_in_order = [w["word"] for w in due]
    assert words_in_order.index("Hund") < words_in_order.index("Katze")

def test_get_due_words_mastered_words_excluded():
    # 10+ attempts, >90% accuracy, streak>=5 → mastered
    progress = {
        "Hund": {"attempts": 20, "correct": 19, "streak": 10, "last_seen": "2026-03-08"},
    }
    due = get_due_words(SAMPLE_WORDS, progress, today="2026-03-08")
    assert all(w["word"] != "Hund" for w in due)
