"""Regenerate presentation/SCRIPT.md from the slides' <aside> speaker notes.

Slide order comes from deck.json. Each heading is the slide's <h1> (cover), else its <h2>,
else its .statement, and the body is the <aside> text exactly as written.
Usage: python presentation/build_script.py
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def text(fragment: str) -> str:
    fragment = re.sub(r"<br\s*/?>", " ", fragment)
    fragment = re.sub(r"<[^>]+>", "", fragment)
    return re.sub(r"[ \t]+", " ", html.unescape(fragment)).strip()


def main() -> None:
    deck = json.loads((HERE / "deck.json").read_text(encoding="utf-8"))
    parts = ["# ReNe presentation script",
             "Speaker notes for each slide, in order. `[click]` marks where to advance a reveal.",
             ""]
    for number, slide in enumerate(deck["order"], start=1):
        source = (HERE / "slides" / f"{slide}.html").read_text(encoding="utf-8")
        title = None
        for pattern in (r"<h1[^>]*>(.*?)</h1>", r"<h2[^>]*>(.*?)</h2>",
                        r'class="statement"[^>]*>(.*?)</p>'):
            match = re.search(pattern, source, re.S)
            if match:
                title = text(match.group(1))
                break
        notes = re.search(r"<aside>(.*?)</aside>", source, re.S)
        body = html.unescape(notes.group(1)).strip() if notes else "(no speaker notes)"
        parts += [f"## {number}. {title or slide}", "", body, ""]
    (HERE / "SCRIPT.md").write_text("\n".join(parts), encoding="utf-8", newline="\n")
    print(f"{len(deck['order'])} slides -> {HERE / 'SCRIPT.md'}")


if __name__ == "__main__":
    main()
