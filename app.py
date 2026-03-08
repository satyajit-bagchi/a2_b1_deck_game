import random
from textual.app import App, ComposeResult
from textual.screen import Screen
from textual.widgets import Header, Footer, Label, Button, Input, ProgressBar
from textual.containers import Container, Vertical
from textual.reactive import reactive
from textual.binding import Binding
from textual import on

from study import (
    load_words, load_sentences, load_hooks, load_progress, save_progress,
    make_article_question, make_translation_question,
    make_type_german_question, make_fill_blank_question,
    make_study_card, check_answer, update_progress, calc_points,
    get_due_words, get_lektions, filter_by_lektion,
    load_highscore, save_highscore,
)

PROGRESS_PATH = "progress.json"
HIGHSCORE_PATH = "highscore.json"
WORDS_PATH    = "wordlist.csv"
SENTENCES_PATH = "sentences.csv"
HOOKS_PATH    = "hooks.csv"

SESSION_SIZE = 20

GAME_MODES = {
    "mixed":       "Mixed  (all types)",
    "articles":    "Articles only  (der / die / das)",
    "translation": "Translations  (multiple choice)",
    "type_german": "Type the German word",
    "fill_blank":  "Fill in the blank  (sentences)",
}

_ALL_WORDS    = None
_ALL_SENTENCES = None
_ALL_HOOKS    = None

def _words():
    global _ALL_WORDS
    if _ALL_WORDS is None:
        _ALL_WORDS = load_words(WORDS_PATH)
    return _ALL_WORDS

def _sentences():
    global _ALL_SENTENCES
    if _ALL_SENTENCES is None:
        _ALL_SENTENCES = load_sentences(SENTENCES_PATH)
    return _ALL_SENTENCES

def _hooks():
    global _ALL_HOOKS
    if _ALL_HOOKS is None:
        _ALL_HOOKS = load_hooks(HOOKS_PATH)
    return _ALL_HOOKS


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

class ChoiceButton(Button):
    can_focus = False


def pick_question(word, all_words, sentences, game_mode="mixed"):
    is_noun = word["part_of_speech"] == "noun"
    has_sentence = word["word"] in sentences

    if game_mode == "articles":
        return make_article_question(word) if is_noun else make_translation_question(word, all_words)
    if game_mode == "translation":
        return make_translation_question(word, all_words)
    if game_mode == "type_german":
        return make_type_german_question(word)
    if game_mode == "fill_blank":
        return make_fill_blank_question(word, sentences) if has_sentence else make_translation_question(word, all_words)

    # mixed
    pool = (["article"] * 2 if is_noun else []) + ["translation"] * 3 + ["type_german"] * 2
    if has_sentence:
        pool += ["fill_blank"]
    qtype = random.choice(pool)
    if qtype == "article":      return make_article_question(word)
    if qtype == "translation":  return make_translation_question(word, all_words)
    if qtype == "type_german":  return make_type_german_question(word)
    return make_fill_blank_question(word, sentences)


# ---------------------------------------------------------------------------
# Shared CSS
# ---------------------------------------------------------------------------

SHARED_CSS = """
Screen { background: $surface; }

.picker-box {
    border: round $primary;
    padding: 2 4;
    width: 64;
    height: auto;
    align: center middle;
}
.picker-title {
    text-style: bold;
    text-align: center;
    margin-bottom: 1;
}
.picker-box Button { width: 1fr; margin: 0 0 1 0; }

#card {
    border: round $primary;
    padding: 1 2;
    margin: 1 2;
    height: auto;
    min-height: 14;
    transition: border 300ms linear;
}
#card.flash-correct { border: round $success; }
#card.flash-wrong   { border: round $error; }

#question-type { color: $text-muted; text-style: italic; margin-bottom: 1; }
#prompt        { text-style: bold; margin-bottom: 1; }
#hint          { color: $text-muted; margin-bottom: 1; }
#sub           { color: $text-muted; margin-bottom: 1; }
#feedback      { height: 3; content-align: center middle; text-style: bold; margin: 0 2; }
.correct { color: $success; }
.wrong   { color: $error; }
#choices        { margin: 1 2; height: auto; }
#choices Button { width: 1fr; margin: 0 0 1 0; }
#text-input     { margin: 1 2; width: 1fr; }
#stats          { margin: 0 2; height: 3; color: $text-muted; }
#progress-bar   { margin: 0 2; }
"""


# ---------------------------------------------------------------------------
# Mixin for highlight navigation (up/down/enter/digit keys)
# ---------------------------------------------------------------------------

class PickerMixin:
    _highlighted_idx: int = 0
    _picker_options: list  # subclass sets this

    def _set_highlight(self, idx: int) -> None:
        self._highlighted_idx = idx
        for i, btn in enumerate(self.query(ChoiceButton)):
            btn.variant = "primary" if i == idx else "default"

    def _on_picker_key(self, event) -> bool:
        """Returns True if the event was consumed."""
        n = len(self._picker_options)
        key = event.key
        if key == "down":
            self._set_highlight(min(self._highlighted_idx + 1, n - 1))
            event.stop(); return True
        if key == "up":
            self._set_highlight(max(self._highlighted_idx - 1, 0))
            event.stop(); return True
        if key == "enter":
            self._pick(self._highlighted_idx); return True
        if event.character and event.character.isdigit():
            idx = int(event.character) - 1
            if 0 <= idx < n:
                self._pick(idx); return True
        return False


# ---------------------------------------------------------------------------
# Main menu
# ---------------------------------------------------------------------------

class MainMenuScreen(Screen, PickerMixin):
    CSS = SHARED_CSS

    _picker_options = ["study", "quiz"]

    def compose(self) -> ComposeResult:
        hs = load_highscore(HIGHSCORE_PATH)
        with Container(classes="picker-box"):
            yield Label(
                f"German A2/B1  |  High score: [bold]{hs}[/bold]",
                classes="picker-title",
            )
            yield ChoiceButton("1.  Study — browse flashcards", variant="primary")
            yield ChoiceButton("2.  Quiz  — test yourself")
        yield Footer()

    def on_key(self, event) -> None:
        self._on_picker_key(event)

    def _pick(self, idx: int) -> None:
        if idx == 0:
            self.app.push_screen(LektionPickerScreen(mode="study"))
        else:
            self.app.push_screen(LektionPickerScreen(mode="quiz"))

    @on(Button.Pressed)
    def on_button_pressed(self, event: Button.Pressed) -> None:
        children = list(self.query(ChoiceButton))
        if event.button in children:
            self._pick(children.index(event.button))


# ---------------------------------------------------------------------------
# Lektion picker
# ---------------------------------------------------------------------------

class LektionPickerScreen(Screen, PickerMixin):
    CSS = SHARED_CSS
    BINDINGS = [(Binding("escape", "app.pop_screen", "Back", key_display="Esc"))]

    def __init__(self, mode: str):
        super().__init__()
        self.mode = mode
        lektions = get_lektions(_words())
        self._lektion_options = ["all"] + lektions   # "all" first
        self._picker_options  = self._lektion_options

    def compose(self) -> ComposeResult:
        title = "Study — choose a chapter" if self.mode == "study" else "Quiz — choose a chapter"
        with Container(classes="picker-box"):
            yield Label(title, classes="picker-title")
            for i, lek in enumerate(self._lektion_options, 1):
                label = f"{i}.  All chapters" if lek == "all" else f"{i}.  Chapter {lek}"
                variant = "primary" if i == 1 else "default"
                yield ChoiceButton(label, variant=variant)
        yield Footer()

    def on_key(self, event) -> None:
        self._on_picker_key(event)

    def _pick(self, idx: int) -> None:
        lektion = self._lektion_options[idx]
        if self.mode == "study":
            self.app.push_screen(FlashcardScreen(lektion=lektion))
        else:
            self.app.push_screen(GameModePickerScreen(lektion=lektion))

    @on(Button.Pressed)
    def on_button_pressed(self, event: Button.Pressed) -> None:
        children = list(self.query(ChoiceButton))
        if event.button in children:
            self._pick(children.index(event.button))


# ---------------------------------------------------------------------------
# Game mode picker (quiz path)
# ---------------------------------------------------------------------------

class GameModePickerScreen(Screen, PickerMixin):
    CSS = SHARED_CSS
    BINDINGS = [(Binding("escape", "app.pop_screen", "Back", key_display="Esc"))]

    _mode_keys = list(GAME_MODES.keys())
    _picker_options = _mode_keys

    def __init__(self, lektion: str):
        super().__init__()
        self.lektion = lektion

    def compose(self) -> ComposeResult:
        chap = "all chapters" if self.lektion == "all" else f"chapter {self.lektion}"
        with Container(classes="picker-box"):
            yield Label(f"Quiz — {chap} — choose mode", classes="picker-title")
            for i, (key, label) in enumerate(GAME_MODES.items(), 1):
                variant = "primary" if i == 1 else "default"
                yield ChoiceButton(f"{i}.  {label}", variant=variant)
        yield Footer()

    def on_key(self, event) -> None:
        self._on_picker_key(event)

    def _pick(self, idx: int) -> None:
        self.app.push_screen(QuizScreen(lektion=self.lektion, game_mode=self._mode_keys[idx]))

    @on(Button.Pressed)
    def on_button_pressed(self, event: Button.Pressed) -> None:
        children = list(self.query(ChoiceButton))
        if event.button in children:
            self._pick(children.index(event.button))


# ---------------------------------------------------------------------------
# Flashcard study screen
# ---------------------------------------------------------------------------

class FlashcardScreen(Screen):
    CSS = SHARED_CSS
    BINDINGS = [
        Binding("escape", "app.pop_screen", "Back",     key_display="Esc"),
        Binding("space",  "flip",           "Flip",     key_display="Space"),
        Binding("left",   "prev",           "Previous", key_display="←"),
        Binding("right",  "next",           "Next",     key_display="→"),
    ]

    def __init__(self, lektion: str):
        super().__init__()
        words = filter_by_lektion(_words(), lektion)
        random.shuffle(words)
        self.cards = [make_study_card(w, _sentences(), _hooks()) for w in words]
        self.idx = 0
        self.flipped = False
        chap = "All chapters" if lektion == "all" else f"Chapter {lektion}"
        self.chapter_label = chap

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Label("", id="stats")
        with Container(id="card"):
            yield Label("", id="question-type")
            yield Label("", id="prompt")
            yield Label("", id="hint")
            yield Label("", id="sub")
        yield Footer()

    def on_mount(self) -> None:
        self._render_card()

    def _render_card(self) -> None:
        card = self.cards[self.idx]
        total = len(self.cards)
        self.query_one("#stats").update(
            f"{self.chapter_label}  |  {self.idx + 1}/{total}"
        )
        if not self.flipped:
            pos = card["article"] + " " if card["article"] else ""
            self.query_one("#question-type").update("[dim]What does this mean?[/dim]")
            self.query_one("#prompt").update(f"[bold]{pos}{card['word']}[/bold]")
            self.query_one("#hint").update("")
            self.query_one("#sub").update("")
        else:
            self.query_one("#question-type").update(f"[dim]{card['part_of_speech']}[/dim]")
            self.query_one("#prompt").update(f"[bold]{card['english']}[/bold]")
            hook = f"[italic]{card['hook']}[/italic]" if card["hook"] else ""
            sent = (f"[dim]{card['sentence_de']}[/dim]\n[dim]{card['sentence_en']}[/dim]"
                    if card["sentence_de"] else "")
            self.query_one("#hint").update(hook)
            self.query_one("#sub").update(sent)

    def action_flip(self) -> None:
        self.flipped = not self.flipped
        self._render_card()

    def action_next(self) -> None:
        self.idx = min(self.idx + 1, len(self.cards) - 1)
        self.flipped = False
        self._render_card()

    def action_prev(self) -> None:
        self.idx = max(self.idx - 1, 0)
        self.flipped = False
        self._render_card()

    def on_key(self, event) -> None:
        if event.key == "enter":
            self.action_flip()
        elif event.key == "l":
            self.action_next()
        elif event.key == "h":
            self.action_prev()


# ---------------------------------------------------------------------------
# Quiz screen
# ---------------------------------------------------------------------------

class QuizScreen(Screen):
    CSS = SHARED_CSS
    BINDINGS = [(Binding("escape", "app.pop_screen", "Menu", key_display="Esc"))]

    points  = reactive(0)
    streak  = reactive(0)
    card_index = reactive(0)

    def __init__(self, lektion: str, game_mode: str = "mixed"):
        super().__init__()
        self.game_mode = game_mode
        self.lektion   = lektion
        self.sentences = _sentences()
        self.progress  = load_progress(PROGRESS_PATH)
        filtered       = filter_by_lektion(_words(), lektion)
        self.due       = get_due_words(filtered, self.progress, session_size=SESSION_SIZE, shuffle=True)
        self.current_q = None
        self.answered  = False
        self._current_choices: list[str] = []
        self._highlighted_idx: int = 0

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Label(id="stats")
        yield ProgressBar(total=len(self.due), id="progress-bar", show_eta=False)
        with Container(id="card"):
            yield Label("", id="question-type")
            yield Label("", id="prompt")
            yield Label("", id="hint")
            yield Label("", id="sub")
        yield Label("", id="feedback")
        yield Vertical(id="choices")
        yield Input(placeholder="Type your answer and press Enter…", id="text-input")
        yield Footer()

    def on_mount(self) -> None:
        self.load_next()

    def load_next(self) -> None:
        self.answered = False
        self.query_one("#feedback").update("")
        self.query_one("#feedback").remove_class("correct", "wrong")

        if self.card_index >= len(self.due):
            prev_hs = load_highscore(HIGHSCORE_PATH)
            save_highscore(self.points, HIGHSCORE_PATH)
            new_hs  = load_highscore(HIGHSCORE_PATH)
            record  = "  🏆 NEW HIGH SCORE!" if self.points > prev_hs and self.points > 0 else f"  Best: {new_hs}"
            self.query_one("#prompt").update("[bold]Session complete![/bold]")
            self.query_one("#question-type").update(f"Score: {self.points} pts{record}")
            self.query_one("#hint").update("Press Escape to go back.")
            self.query_one("#sub").update("")
            self.query_one("#choices").remove_children()
            self.query_one("#text-input").display = False
            return

        word = self.due[self.card_index]
        self.current_q = pick_question(word, filter_by_lektion(_words(), self.lektion), self.sentences, self.game_mode)
        self._render_question()

    def _render_question(self) -> None:
        q = self.current_q
        type_labels = {
            "article":     "Fill in the article  [dim](1/2/3)[/dim]",
            "translation": "Choose the translation  [dim](1–4)[/dim]",
            "type_german": "Type the German word  [dim](then Enter)[/dim]",
            "fill_blank":  "Fill in the blank  [dim](then Enter)[/dim]",
        }
        self.query_one("#question-type").update(type_labels[q["type"]])
        self.query_one("#prompt").update(q.get("prompt") or q.get("word", ""))
        self.query_one("#hint").update(q.get("hint", ""))
        self.query_one("#sub").update(q.get("translation", ""))

        choices_box = self.query_one("#choices")
        choices_box.remove_children()
        text_input  = self.query_one("#text-input", Input)

        if "choices" in q:
            self._current_choices   = q["choices"]
            self._highlighted_idx   = 0
            text_input.display = False
            self.set_focus(None)
            for i, choice in enumerate(q["choices"], 1):
                choices_box.mount(ChoiceButton(f"{i}.  {choice}", variant="primary" if i == 1 else "default"))
        else:
            self._current_choices = []
            text_input.display = True
            text_input.value   = ""
            text_input.focus()

        self._update_stats()

    def _update_stats(self) -> None:
        done, total = self.card_index, len(self.due)
        hs = load_highscore(HIGHSCORE_PATH)
        chap = "All" if self.lektion == "all" else f"Ch.{self.lektion}"
        mode = GAME_MODES[self.game_mode].split("  ")[0]
        if self.streak >= 10:
            streak_txt = f"[bold yellow]🔥×{self.streak} (+20)[/bold yellow]"
        elif self.streak >= 5:
            streak_txt = f"[bold]🔥×{self.streak} (+10)[/bold]"
        elif self.streak >= 3:
            streak_txt = f"[bold green]🔥×{self.streak} (+5)[/bold green]"
        else:
            streak_txt = str(self.streak)
        self.query_one("#stats").update(
            f"[dim]{chap} · {mode}[/dim]  |  "
            f"Pts: [bold]{self.points}[/bold]  Best: [bold]{hs}[/bold]  |  "
            f"Streak: {streak_txt}  |  {done}/{total}"
        )
        self.query_one(ProgressBar).progress = done

    def _set_highlight(self, idx: int) -> None:
        self._highlighted_idx = idx
        for i, btn in enumerate(self.query_one("#choices").children):
            btn.variant = "primary" if i == idx else "default"

    def _handle_answer(self, answer: str) -> None:
        if self.answered or not answer:
            return
        self.answered = True

        q            = self.current_q
        word_entry   = self.progress.get(q["answer"], {"streak": 0})
        delta        = calc_points(correct=check_answer(q, answer), streak=word_entry.get("streak", 0))
        correct      = check_answer(q, answer)
        self.points += delta
        update_progress(self.progress, self.due[self.card_index]["word"], correct)
        save_progress(self.progress, PROGRESS_PATH)

        fb = self.query_one("#feedback")
        card = self.query_one("#card")
        if correct:
            self.streak += 1
            fb.update(f"Correct! +{delta} pts  🔥 {self.streak}")
            fb.set_classes("correct")
            fb.styles.opacity = 0.0
            fb.styles.animate("opacity", value=1.0, duration=0.3)
            card.add_class("flash-correct")
            self.set_timer(0.4, lambda: card.remove_class("flash-correct"))
        else:
            self.streak = 0
            fb.update(f"Wrong — answer: {q['answer']}  ({delta} pts)")
            fb.set_classes("wrong")
            fb.styles.opacity = 0.0
            fb.styles.animate("opacity", value=1.0, duration=0.3)
            card.add_class("flash-wrong")
            self.set_timer(0.4, lambda: card.remove_class("flash-wrong"))

        self._update_stats()
        self.set_timer(1.4, self._advance)

    def _advance(self) -> None:
        self.card_index += 1
        self.load_next()

    def on_key(self, event) -> None:
        if not self._current_choices:
            return
        key = event.key
        if key == "down":
            self._set_highlight(min(self._highlighted_idx + 1, len(self._current_choices) - 1))
            event.stop()
        elif key == "up":
            self._set_highlight(max(self._highlighted_idx - 1, 0))
            event.stop()
        elif key == "enter":
            self._handle_answer(self._current_choices[self._highlighted_idx])
        elif event.character and event.character.isdigit():
            idx = int(event.character) - 1
            if 0 <= idx < len(self._current_choices):
                self._handle_answer(self._current_choices[idx])

    @on(Button.Pressed)
    def on_button_pressed(self, event: Button.Pressed) -> None:
        children = list(self.query_one("#choices").children)
        if event.button in children:
            self._handle_answer(self._current_choices[children.index(event.button)])

    @on(Input.Submitted)
    def on_input_submitted(self, event: Input.Submitted) -> None:
        self._handle_answer(event.value.strip())


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

class FlashCard(App):
    BINDINGS = [Binding("ctrl+q", "quit", "Quit", key_display="Ctrl+Q")]

    def on_mount(self) -> None:
        self.push_screen(MainMenuScreen())


if __name__ == "__main__":
    FlashCard().run()
