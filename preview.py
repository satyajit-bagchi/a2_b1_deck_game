import csv
from pathlib import Path

OPTIONAL_CSVS = {
    "sentences.csv":  ("example_de", "example_en"),
    "hooks.csv":      ("hook",),
    "audio.csv":      ("audio_file",),
    "images.csv":     ("image_file",),
    "frequency.csv":  ("frequency_score",),
}

ALL_FIELDS = ("word", "article", "part_of_speech", "english", "lektion",
              "example_de", "example_en", "hook", "audio_file", "image_file", "frequency_score")

HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="UTF-8">
<title>German A2/B1 Deck Preview</title>
<style>
  body {{ font-family: sans-serif; margin: 0; background: #f5f5f5; }}
  header {{ background: #2c3e50; color: white; padding: 1rem 2rem; display: flex; align-items: center; gap: 1rem; }}
  header h1 {{ margin: 0; font-size: 1.2rem; }}
  #count {{ font-size: 0.9rem; opacity: 0.7; }}
  #controls {{ padding: 1rem 2rem; background: white; border-bottom: 1px solid #ddd; display: flex; gap: 1rem; flex-wrap: wrap; }}
  select, input {{ padding: 0.4rem 0.6rem; border: 1px solid #ccc; border-radius: 4px; }}
  #grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 1rem; padding: 1.5rem 2rem; }}
  .card {{ background: white; border-radius: 8px; box-shadow: 0 1px 4px rgba(0,0,0,.1); padding: 1rem; }}
  .word {{ font-size: 1.3rem; font-weight: bold; }}
  .article {{ color: #e74c3c; font-size: 1.1rem; margin-right: 0.3rem; }}
  .pos {{ font-size: 0.75rem; background: #ecf0f1; border-radius: 3px; padding: 0.1rem 0.4rem; color: #555; }}
  .lektion {{ font-size: 0.75rem; color: #999; float: right; }}
  .english {{ color: #555; margin: 0.3rem 0; }}
  .image {{ width: 100%; max-height: 140px; object-fit: cover; border-radius: 4px; margin: 0.5rem 0; }}
  .example-de {{ font-style: italic; color: #2980b9; font-size: 0.9rem; margin-top: 0.5rem; }}
  .example-en {{ color: #7f8c8d; font-size: 0.85rem; }}
  .hook {{ background: #fffbe6; border-left: 3px solid #f39c12; padding: 0.4rem 0.6rem; font-size: 0.85rem; margin-top: 0.5rem; color: #7d6608; }}
  audio {{ width: 100%; margin-top: 0.5rem; height: 32px; }}
  .freq {{ font-size: 0.75rem; color: white; background: #27ae60; border-radius: 3px; padding: 0.1rem 0.4rem; float: right; margin-left: 0.3rem; }}
  .freq.low {{ background: #e74c3c; }}
  .freq.mid {{ background: #f39c12; }}
  .hidden {{ display: none; }}
</style>
</head>
<body>
<header>
  <h1>German A2/B1 Deck Preview</h1>
  <span id="count"></span>
</header>
<div id="controls">
  <input id="search" type="text" placeholder="Search word or translation..." oninput="applyFilters()">
  <select id="filterLektion" onchange="applyFilters()">
    <option value="">All Lektions</option>
    {lektion_options}
  </select>
  <select id="filterPos" onchange="applyFilters()">
    <option value="">All Parts of Speech</option>
    {pos_options}
  </select>
  <label style="display:flex;align-items:center;gap:0.4rem;">
    Min frequency:
    <input id="freqSlider" type="range" min="0" max="7" step="0.5" value="0" oninput="updateFreqLabel();applyFilters()">
    <span id="freqLabel">0</span>
  </label>
</div>
<div id="grid">{cards}</div>
<script>
  function updateFreqLabel() {{
    document.getElementById('freqLabel').textContent = document.getElementById('freqSlider').value;
  }}
  function applyFilters() {{
    const search = document.getElementById('search').value.toLowerCase();
    const lektion = document.getElementById('filterLektion').value;
    const pos = document.getElementById('filterPos').value;
    const minFreq = parseFloat(document.getElementById('freqSlider').value);
    let visible = 0;
    document.querySelectorAll('.card').forEach(card => {{
      const match = (!search || card.dataset.word.includes(search) || card.dataset.english.includes(search))
                 && (!lektion || card.dataset.lektion === lektion)
                 && (!pos || card.dataset.pos === pos)
                 && parseFloat(card.dataset.freq || 0) >= minFreq;
      card.classList.toggle('hidden', !match);
      if (match) visible++;
    }});
    document.getElementById('count').textContent = visible + ' cards';
  }}
  document.getElementById('count').textContent = document.querySelectorAll('.card').length + ' cards';
</script>
</body>
</html>"""

CARD_TEMPLATE = """\
<div class="card" data-word="{word_lower}" data-english="{english_lower}" data-lektion="{lektion}" data-pos="{pos}" data-freq="{freq}">
  <span class="lektion">L{lektion}</span>
  <span class="freq {freq_class}">{freq}</span>
  <span class="article">{article}</span><span class="word">{word}</span>
  <span class="pos">{pos}</span>
  <div class="english">{english}</div>
  {image_html}
  {example_de_html}
  {example_en_html}
  {hook_html}
  {audio_html}
</div>"""


def _read_csv(path):
    if not Path(path).exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {r["word"]: r for r in csv.DictReader(f)}


def merge_csvs(data_dir="."):
    data_dir = Path(data_dir)
    with open(data_dir / "wordlist.csv", encoding="utf-8") as f:
        words = list(csv.DictReader(f))

    lookups = {name: _read_csv(data_dir / name) for name in OPTIONAL_CSVS}

    rows = []
    for w in words:
        row = dict(w)
        for csv_name, fields in OPTIONAL_CSVS.items():
            match = lookups[csv_name].get(w["word"], {})
            for field in fields:
                row[field] = match.get(field, "")
        rows.append(row)
    return rows


def generate_preview(rows):
    lektions = sorted({r["lektion"] for r in rows}, key=lambda x: int(x) if str(x).isdigit() else x)
    pos_values = sorted({r["part_of_speech"] for r in rows})

    lektion_options = "\n".join(f'<option value="{l}">{l}</option>' for l in lektions)
    pos_options = "\n".join(f'<option value="{p}">{p}</option>' for p in pos_values)

    cards = []
    for r in rows:
        def _div(cls, val): return f'<div class="{cls}">{val}</div>' if val else ""
        image_html    = f'<img class="image" src="images/{r["image_file"]}" alt="{r["word"]}">' if r.get("image_file") else ""
        audio_html    = f'<audio controls src="audio/{r["audio_file"]}"></audio>' if r.get("audio_file") else ""
        freq          = float(r.get("frequency_score") or 0)
        freq_class    = "low" if freq < 3 else ("mid" if freq < 4.5 else "")
        cards.append(CARD_TEMPLATE.format(
            word=r["word"], word_lower=r["word"].lower(),
            article=r["article"], pos=r["part_of_speech"],
            english=r["english"], english_lower=r["english"].lower(),
            lektion=r["lektion"],
            example_de_html=_div("example-de", r.get("example_de", "")),
            example_en_html=_div("example-en", r.get("example_en", "")),
            hook_html=_div("hook", r.get("hook", "")),
            image_html=image_html, audio_html=audio_html,
            freq=freq, freq_class=freq_class,
        ))

    return HTML_TEMPLATE.format(
        lektion_options=lektion_options,
        pos_options=pos_options,
        cards="\n".join(cards),
    )


def save_preview(rows, path):
    Path(path).write_text(generate_preview(rows), encoding="utf-8")


if __name__ == "__main__":
    rows = merge_csvs(".")
    out = Path("preview.html")
    save_preview(rows, out)
    print(f"Saved preview to {out} ({len(rows)} cards)")
