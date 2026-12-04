"""Package the four draft sources, shared runtime, and browser previews in one offline HTML file."""
import argparse
import base64
import html
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DRAFTS = [
    ("index-room", "Index Room", "Aligned text makes a long collection quick to scan, with fewer visual cues for recognizing an edition."),
    ("paperback-shelf", "Paperback Shelf", "Distinct jackets help you recognize an edition at a glance, while only a few titles fit on a phone screen."),
    ("reading-desk", "Reading Desk", "A compact Resume row puts your current book first, with the rest of the collection grouped by reading status."),
    ("book-and-editions", "Book and Editions", "A dedicated view exposes each translation’s languages and saved place, with a separate step for switching works."),
]


def inline_json(value):
    return json.dumps(value, ensure_ascii=False).replace("<", r"\u003c")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previews", type=Path, help="Directory containing 1100 × 600 browser captures named <draft>.webp")
    args = parser.parse_args()

    designs = {}
    cards = []
    for slug, name, note in DRAFTS:
        draft = (ROOT / f"{slug}.html").read_text()
        designs[slug] = {"name": name, "note": note, "html": draft}
        preview = base64.b64encode((args.previews / f"{slug}.webp").read_bytes()).decode("ascii")
        cards.append(
            f'<article class="design"><a href="#{slug}">'
            f'<div class="caption"><h2>{html.escape(name)}</h2><span aria-hidden="true">↗</span></div>'
            f'<img width="1100" height="600" src="data:image/webp;base64,{preview}" alt=""></a>'
            f'<p>{html.escape(note)}</p></article>'
        )

    shared = {
        "css": (ROOT / "library.css").read_text(),
        "data": (ROOT / "library-data.js").read_text(),
        "runtime": (ROOT / "library-runtime.js").read_text(),
    }
    template = (ROOT / "source" / "showcase.template").read_text()
    output = (
        template.replace("%%CARDS%%", "\n    ".join(cards))
        .replace("%%DESIGNS%%", inline_json(designs))
        .replace("%%SHARED%%", inline_json(shared))
    )
    (ROOT / "library-showcase.html").write_text(output)


if __name__ == "__main__":
    main()
