import csv
import json
import random
from datetime import date


def load_words(path="wordlist.csv"):
    with open(path) as f:
        return list(csv.DictReader(f))


def load_sentences(path="sentences.csv"):
    with open(path) as f:
        return {row["word"]: {"example_de": row["example_de"], "example_en": row["example_en"]}
                for row in csv.DictReader(f)}


def load_hooks(path="hooks.csv"):
    with open(path) as f:
        return {row["word"]: row["hook"] for row in csv.DictReader(f)}


def load_progress(path="progress.json"):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save_progress(progress, path="progress.json"):
    with open(path, "w") as f:
        json.dump(progress, f, indent=2)


def make_article_question(word):
    if word["part_of_speech"] != "noun":
        raise ValueError("article questions only for nouns")
    return {
        "type": "article",
        "word": word["word"],
        "answer": word["article"],
        "choices": ["der", "die", "das"],
    }


def make_translation_question(word, all_words):
    distractors = [w["english"] for w in all_words if w["word"] != word["word"]]
    choices = random.sample(distractors, min(3, len(distractors)))
    choices.append(word["english"])
    random.shuffle(choices)
    return {
        "type": "translation",
        "word": word["word"],
        "answer": word["english"],
        "choices": choices,
    }


def make_type_german_question(word):
    hint = f"{word['article']} ___" if word["part_of_speech"] == "noun" else ""
    return {
        "type": "type_german",
        "prompt": word["english"],
        "answer": word["word"],
        "hint": hint,
    }


def make_fill_blank_question(word, sentences):
    if word["word"] not in sentences:
        raise ValueError(f"no sentence for {word['word']}")
    s = sentences[word["word"]]
    blanked = s["example_de"].replace(word["word"], "___")
    return {
        "type": "fill_blank",
        "prompt": blanked,
        "answer": word["word"],
        "translation": s["example_en"],
    }


def make_study_card(word, sentences, hooks):
    s = sentences.get(word["word"], {})
    return {
        "word": word["word"],
        "article": word["article"],
        "english": word["english"],
        "part_of_speech": word["part_of_speech"],
        "sentence_de": s.get("example_de", ""),
        "sentence_en": s.get("example_en", ""),
        "hook": hooks.get(word["word"], ""),
    }


def check_answer(question, answer):
    return question["answer"].lower() == answer.lower()


_STREAK_TIERS = [(10, 20), (5, 10), (3, 5)]  # (min_streak, bonus)

def calc_points(correct, streak):
    if not correct:
        return -3
    bonus = next((b for threshold, b in _STREAK_TIERS if streak >= threshold), 0)
    return 10 + bonus


def load_highscore(path="highscore.json"):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return 0


def save_highscore(score, path="highscore.json"):
    current = load_highscore(path)
    if score > current:
        with open(path, "w") as f:
            json.dump(score, f)


def update_progress(progress, word, correct):
    entry = progress.get(word, {"attempts": 0, "correct": 0, "streak": 0, "last_seen": ""})
    entry["attempts"] += 1
    if correct:
        entry["correct"] += 1
        entry["streak"] += 1
    else:
        entry["streak"] = 0
    entry["last_seen"] = str(date.today())
    progress[word] = entry


def _accuracy(entry):
    if entry["attempts"] == 0:
        return 0
    return entry["correct"] / entry["attempts"]


def _is_mastered(entry):
    return (
        entry["attempts"] >= 10
        and _accuracy(entry) > 0.9
        and entry["streak"] >= 5
    )


def get_due_words(all_words, progress, today=None, session_size=None, shuffle=False):
    due = []
    for w in all_words:
        entry = progress.get(w["word"])
        if entry and _is_mastered(entry):
            continue
        due.append(w)

    def sort_key(w):
        entry = progress.get(w["word"])
        if not entry:
            return 1.0  # new words get middle priority
        return _accuracy(entry)  # weak words (low accuracy) sort first

    due.sort(key=sort_key)
    if shuffle:
        random.shuffle(due)
    if session_size is not None:
        due = due[:session_size]
    return due


def get_lektions(all_words):
    seen = []
    for w in all_words:
        lek = w["lektion"].strip()
        if lek.isdigit() and lek not in seen:
            seen.append(lek)
    return sorted(seen, key=int)


def filter_by_lektion(all_words, lektion):
    if lektion == "all":
        return [w for w in all_words if w["lektion"].strip().isdigit()]
    return [w for w in all_words if w["lektion"].strip() == lektion]


# --- CLI ---

def _ask(question, total_points, session_num):
    print(f"\n[{session_num}] Points: {total_points}")
    print(f"  {question['word']}")
    if question["type"] == "article":
        print("  Fill in the article: der / die / das")
        ans = input("  > ").strip()
    else:
        for i, c in enumerate(question["choices"], 1):
            print(f"  {i}. {c}")
        raw = input("  > ").strip()
        try:
            ans = question["choices"][int(raw) - 1]
        except (ValueError, IndexError):
            ans = raw
    return ans


def run_session(words_path="wordlist.csv", progress_path="progress.json"):
    words = load_words(words_path)
    progress = load_progress(progress_path)
    due = get_due_words(words, progress)

    if not due:
        print("Nothing due. You've mastered everything!")
        return

    points = 0
    for i, word in enumerate(due, 1):
        if word["part_of_speech"] == "noun" and random.random() < 0.5:
            q = make_article_question(word)
        else:
            q = make_translation_question(word, words)

        ans = _ask(q, points, i)
        correct = check_answer(q, ans)
        entry = progress.get(word["word"], {"streak": 0})
        streak = entry.get("streak", 0)
        delta = calc_points(correct, streak)
        points += delta
        update_progress(progress, word["word"], correct)

        if correct:
            print(f"  Correct! +{delta} pts")
        else:
            print(f"  Wrong. Answer: {q['answer']}  {delta} pts")

        save_progress(progress, progress_path)

    print(f"\nSession done. Total points: {points}")


if __name__ == "__main__":
    run_session()
