"""Browse the local launch catalog and read completed bilingual bundles."""

import argparse
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit


SCRIPTS = Path(__file__).resolve().parent
LANGUAGES = {"en": "English", "es": "Spanish", "fr": "French", "de": "German", "it": "Italian"}
TITLES = {
    "sherlock-holmes": "The Adventures of Sherlock Holmes",
    "alice-in-wonderland": "Alice’s Adventures in Wonderland",
    "pride-and-prejudice": "Pride and Prejudice",
    "dorian-gray": "The Picture of Dorian Gray",
    "christmas-carol": "A Christmas Carol",
    "jekyll-and-hyde": "Strange Case of Dr Jekyll and Mr Hyde",
    "cuentos-de-la-selva": "Cuentos de la selva",
    "lazarillo": "Lazarillo de Tormes",
    "le-petit-prince": "Le Petit Prince",
    "tour-du-monde": "Le Tour du monde en quatre-vingts jours",
    "contes-de-perrault": "Contes de Perrault",
    "die-verwandlung": "Die Verwandlung",
    "grimms-maerchen": "Grimms Märchen",
    "i-promessi-sposi": "I promessi sposi",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def title(book):
    slug = book["id"]
    return TITLES.get(slug, slug.replace("-", " ").title())


def reader_url(book, language, page=1):
    return f"/{book['id']}?{urlencode({'lang': language, 'page': page})}"


def document(heading, body, *, reader=False):
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(heading)} · Babeling</title>
<link rel="stylesheet" href="/preview.css">
</head><body><main class="{'reader' if reader else 'catalog'}">{body}</main></body></html>"""


def catalog(books, root):
    ready, preparing = [], []
    for book in books.values():
        source = LANGUAGES[book["source"]]
        name = escape(title(book))
        marker = root / book["id"] / "complete.json"
        if marker.is_file():
            manifest = read(marker)
            links = " ".join(
                f'<a href="{escape(reader_url(book, target))}" '
                f'aria-label="{name} in {LANGUAGES[target]}">{LANGUAGES[target]}</a>'
                for src, target in manifest["pairs"] if src == book["source"]
            )
            ready.append(f"<li><h3>{name}</h3><span>{source} · {manifest['pages']} pages</span>"
                         f'<div class="editions">{links}</div></li>')
        else:
            targets = ", ".join(LANGUAGES[target] for target in book["targets"])
            preparing.append(f"<li><h3>{name}</h3><span>{source}</span><span>{targets}</span></li>")
    available = f'<ul>{"".join(ready)}</ul>' if ready else "<p>Finished books will appear here.</p>"
    pending = f'<h2>Preparing <span>{len(preparing)}</span></h2><ul>{"".join(preparing)}</ul>' if preparing else ""
    return document("Catalog", f"""
<header><p class="eyebrow">Babeling</p><h1>Catalog</h1></header>
<section aria-label="Catalog books">
<h2>Ready to read <span>{len(ready)} of {len(books)}</span></h2>
<div class="columns"><span>Title</span><span>Original</span><span>Translations</span></div>
{available}{pending}</section>""")


def passage(book, manifest, bundle, target, page):
    source = book["source"]
    source_name, target_name = LANGUAGES[source], LANGUAGES[target]
    directory = bundle / "pages" / f"{page:05}"
    source_paragraphs = read(directory / f"{source}.json")["paragraphs"]
    target_paragraphs = read(directory / f"{target}.json")["paragraphs"]
    rows = []
    for original, translation in zip(source_paragraphs, target_paragraphs, strict=True):
        if original["par_id"] != translation["par_id"]:
            raise ValueError("Catalog paragraph IDs differ")
        left, right = (escape(" ".join(s["target"] for s in part["sentences"]))
                       for part in (original, translation))
        rows.append(f'<div class="passage-row"><p lang="{source}">{left}</p><p lang="{target}">{right}</p></div>')

    pages = manifest["pages"]
    previous = f'<a href="{escape(reader_url(book, target, page - 1))}">Previous</a>' if page > 1 else ""
    forward = f'<a href="{escape(reader_url(book, target, page + 1))}">Next</a>' if page < pages else ""
    name = escape(title(book))
    return document(title(book), f"""
<header><a href="/">← Catalog</a><h1>{name}</h1></header>
<div class="passage-row language-labels"><span>{source_name} original</span><span>{target_name} translation</span></div>
<section aria-label="Bilingual text">{"".join(rows)}</section>
<nav class="pagination" aria-label="Pages">
<span>{previous}</span>
<form action="/{book['id']}">
<input type="hidden" name="lang" value="{target}">
<label>Page <input type="number" name="page" value="{page}" min="1" max="{pages}" required> of {pages}</label>
<button>Go</button>
</form>
<span>{forward}</span>
</nav>""", reader=True)


class Preview(BaseHTTPRequestHandler):
    def send_page(self, html, status=HTTPStatus.OK, content_type="text/html"):
        data = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def message(self, text, status):
        self.send_page(document("Catalog", f'<p><a href="/">← Catalog</a></p><h1>{text}</h1>'), status)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/preview.css":
            self.send_page((SCRIPTS / "catalog_preview.css").read_text(encoding="utf-8"),
                           content_type="text/css")
            return
        if url.path == "/":
            self.send_page(catalog(self.server.books, self.server.root))
            return
        book = self.server.books.get(url.path.removeprefix("/"))
        if not book:
            self.message("Book not found", HTTPStatus.NOT_FOUND)
            return
        bundle = self.server.root / book["id"]
        marker = bundle / "complete.json"
        if not marker.is_file():
            self.message("This book is still being prepared", HTTPStatus.NOT_FOUND)
            return
        manifest = read(marker)
        query = parse_qs(url.query, keep_blank_values=True)
        target = query.get("lang", book["targets"])[0]
        page_text = query.get("page", ["1"])[0]
        page = int(page_text) if page_text.isascii() and page_text.isdecimal() and len(page_text) <= 8 else 0
        if [book["source"], target] not in manifest["pairs"] or not 1 <= page <= manifest["pages"]:
            self.message("Translation or page not found", HTTPStatus.NOT_FOUND)
            return
        try:
            html = passage(book, manifest, bundle, target, page)
        except (FileNotFoundError, ValueError, KeyError) as exc:
            self.log_error("Could not read bundle %s page %d: %s", book["id"], page, exc)
            self.message("This page is temporarily unavailable", HTTPStatus.SERVICE_UNAVAILABLE)
            return
        self.send_page(html)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=SCRIPTS.parent / "work" / "launch-catalog")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Preview) as server:
        server.root = args.output.resolve()
        server.books = {book["id"]: book for book in read(SCRIPTS / "launch_catalog.json")}
        print(f"Catalog preview at http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
