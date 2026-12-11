"""List popular Project Gutenberg ebooks and optionally save their illustrated EPUBs."""

from __future__ import annotations

import argparse
import re
import shutil
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

CATALOG = "https://www.gutenberg.org/ebooks/search.opds/?sort_order=downloads"
MIRROR = "https://gutenberg.pglaf.org/cache/epub"
ATOM = "{http://www.w3.org/2005/Atom}"
DEFAULT_DIR = Path(__file__).resolve().parents[1] / "data" / "gutenberg"


def top_books(count, language=None):
    """Follow the live catalog's ranking across as many pages as needed."""
    url = f"{CATALOG}&query=l.{language}" if language else CATALOG
    visited = set()
    seen_ids = set()
    while url:
        if url in visited:
            raise ValueError("Catalog pagination repeated a page")
        visited.add(url)
        with urlopen(url, timeout=60) as response:
            feed = ET.parse(response).getroot()
        if feed.tag != ATOM + "feed":
            raise ValueError("Expected a Gutenberg OPDS feed")
        for entry in feed.findall(ATOM + "entry"):
            identifier = entry.findtext(ATOM + "id", "")
            match = re.search(r"/ebooks/(\d+)\.opds$", identifier)
            if not match:
                raise ValueError(f"Unrecognized catalog entry: {identifier}")
            book_id = int(match[1])
            if book_id in seen_ids:
                continue
            seen_ids.add(book_id)
            title = " ".join(entry.findtext(ATOM + "title", "").split())
            author = " ".join(entry.findtext(ATOM + "content", "").split())
            yield book_id, title, author
            if len(seen_ids) == count:
                return
        link = feed.find(f"{ATOM}link[@rel='next']")
        url = urljoin(url, link.attrib["href"]) if link is not None else None


def valid_epub(path):
    try:
        with ZipFile(path) as archive:
            return (
                archive.read("mimetype") == b"application/epub+zip"
                and "META-INF/container.xml" in archive.namelist()
                and archive.testzip() is None
            )
    except (BadZipFile, KeyError):
        return False


def download_book(book_id, title, directory):
    # Reserve room for the edition ID and file extension on common filesystems.
    label = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", title)
    label = " ".join(label.split()).encode("utf-8")[:180].decode("utf-8", "ignore")
    label = label.strip(" .") or "Untitled"
    folder = directory / f"{label} (PG {book_id})"
    for suffix in ("images-3", "images"):
        name = f"pg{book_id}-{suffix}.epub"
        edition = "EPUB 3" if suffix == "images-3" else "EPUB 2"
        destination = folder / f"{label} ({edition}).epub"
        if destination.is_file() and valid_epub(destination):
            return f"Already saved {destination}"
        legacy = directory / name
        if legacy.is_file() and valid_epub(legacy):
            folder.mkdir(exist_ok=True)
            legacy.replace(destination)
            return f"Moved {name} to {destination}"
        url = f"{MIRROR}/{book_id}/{name}"
        try:
            response = urlopen(url, timeout=60)
        except HTTPError as exc:
            if exc.code in (404, 410):
                continue
            raise
        with response, tempfile.TemporaryDirectory(dir=directory) as staging:
            partial = Path(staging) / name
            with partial.open("wb") as output:
                shutil.copyfileobj(response, output)
            if not valid_epub(partial):
                raise ValueError(f"Invalid EPUB from {url}")
            folder.mkdir(exist_ok=True)
            partial.replace(destination)
        return f"Saved {destination}"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=int, default=100, metavar="N",
                        help="number of ranked catalog entries to list (default: 100)")
    parser.add_argument("--languages", nargs="+", metavar="CODE",
                        help="rank the top N separately for each language (e.g. en es fr)")
    parser.add_argument("--download", action="store_true",
                        help="save each illustrated EPUB in its title folder, preferring EPUB 3")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_DIR,
                        help="download directory (default: data/gutenberg in the repo)")
    args = parser.parse_args()
    if args.top < 1:
        parser.error("--top must be at least 1")

    failed = False
    if args.download:
        args.output_dir.mkdir(parents=True, exist_ok=True)
    languages = list(dict.fromkeys(code.lower() for code in args.languages or []))
    if any(not re.fullmatch(r"[a-z]{2,3}", code) for code in languages):
        parser.error("--languages expects two- or three-letter language codes")
    header = "Rank\tGutenberg ID\tTitle\tAuthor"
    print("Language\t" + header if languages else header)
    attempted_download = False
    for language in languages or [None]:
        prefix = f"{language}\t" if language else ""
        listed = 0
        for listed, (book_id, title, author) in enumerate(top_books(args.top, language), 1):
            print(f"{prefix}{listed}\t{book_id}\t{title}\t{author}", flush=True)
            if args.download:
                if attempted_download:
                    time.sleep(2)
                attempted_download = True
                try:
                    result = download_book(book_id, title, args.output_dir)
                    print(result or f"Skipped {book_id}: no illustrated EPUB on mirror",
                          file=sys.stderr)
                except (OSError, HTTPException, ValueError) as exc:
                    print(f"Download failed for {book_id}: {exc}", file=sys.stderr)
                    failed = True
        if listed < args.top:
            print(f"{language or 'Global'} catalog ended after {listed} entries.", file=sys.stderr)
    return int(failed)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, HTTPException, ValueError, ET.ParseError) as error:
        sys.exit(f"Gutenberg: {error}")
