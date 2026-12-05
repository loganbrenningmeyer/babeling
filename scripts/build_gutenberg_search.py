"""Build and atomically publish the Gutenberg Find a Book index."""
import argparse
import fcntl
import os
import shutil
import time
from collections import defaultdict
from contextlib import closing
import json
import unicodedata
import sqlite3
import tarfile
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit

DATABASE = Path(os.environ.get("GUTENBERG_CATALOG_PATH") or (Path(__file__).resolve().parents[1] / "services/api/.local/gutenberg.sqlite")).resolve()
WEEK = 7 * 24 * 60 * 60
RESERVE_BYTES = 150_000_000
ARCHIVE = "https://www.gutenberg.org/cache/epub/feeds/rdf-files.tar.bz2"
NS = {"rel": "http://id.loc.gov/vocabulary/relators/", "pg": "http://www.gutenberg.org/2009/pgterms/", "dc": "http://purl.org/dc/terms/",
      "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#"}
ABOUT = f"{{{NS['rdf']}}}about"


def work_key(record):
    def normalize(text):
        text = unicodedata.normalize("NFC", text).casefold()
        # Keep letters, marks and symbols intact; punctuation separates words.
        text = "".join(" " if unicodedata.category(char).startswith("P") else char for char in text)
        return " ".join(text.split())

    def names(field):
        return tuple(sorted({normalize(value) for value in record[field] if value.strip()}))

    title = normalize(record["title"])
    authors, languages = names("authors"), names("languages")
    if not (title and authors and languages):
        return (record["id"],)
    return title, authors, languages, names("translators")


def parse_book(xml):
    book = ET.fromstring(xml).find("pg:ebook", NS)
    if book is None:
        return None
    files = [file.get(ABOUT, "") for file in book.findall("dc:hasFormat/pg:file", NS)]
    urls = [url for url in files if urlsplit(url).hostname == "www.gutenberg.org" and url.startswith("https://")]
    epub = next((url for suffix in (".epub3.images", ".epub.images", ".epub.noimages", ".epub")
                 for url in urls if url.endswith(suffix)), None)
    if not epub:
        return None
    def values(path):
        return [node.text.strip() for node in book.findall(path, NS) if node.text]

    authors = values("dc:creator//pg:name")
    languages = values("dc:language//rdf:value")
    title = book.findtext("dc:title", "", NS)
    book_id = int(book.attrib[ABOUT].split("/")[-1])
    record = dict(id=book_id, title=title, authors=authors, languages=languages,
                  translators=values("rel:trl//pg:name"), summaries=values("pg:marc520"), epubUrl=epub,
                  downloadCount=int(book.findtext("pg:downloads", "0", NS)),
                  coverUrl=next((url for url in urls if url.endswith(".cover.medium.jpg")), None))
    return work_key(record), book_id, title, " ".join(authors), " ".join(languages), record["downloadCount"], json.dumps(record, ensure_ascii=False)


def check_space(directory, required):
    free = shutil.disk_usage(directory).free
    if free < required:
        raise RuntimeError(f"Gutenberg refresh needs {required:,} free bytes, found {free:,}")


def catalog_is_current():
    if not DATABASE.exists() or time.time() - DATABASE.stat().st_mtime >= WEEK:
        return False
    try:
        with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
            return db.execute("PRAGMA user_version").fetchone()[0] == 2
    except sqlite3.DatabaseError:
        return False


def main(archive_url=ARCHIVE, *, if_stale=False):
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with DATABASE.with_name(DATABASE.name + ".refresh.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Gutenberg refresh already running")
            return

        # Recover only our unpublished build files after a container interruption.
        staged = DATABASE.with_name(DATABASE.name + ".building")
        for unfinished in (staged, Path(str(staged) + "-journal")):
            unfinished.unlink(missing_ok=True)

        current_size = DATABASE.stat().st_size if DATABASE.exists() else 0
        if if_stale and catalog_is_current():
            return
        check_space(DATABASE.parent, RESERVE_BYTES + max(180_000_000, current_size))
        try:
            build(staged, archive_url)
            staged.replace(DATABASE)
            print(f"Published Gutenberg index at {DATABASE}")
        finally:
            staged.unlink(missing_ok=True)


def build(staged, archive_url):
    db = sqlite3.connect(staged)
    try:
        db.execute("CREATE TABLE books(id INTEGER PRIMARY KEY, downloads INTEGER, record TEXT)")
        db.execute("CREATE VIRTUAL TABLE search USING fts5(title, authors, languages)")
        groups = defaultdict(list)
        with urlopen(archive_url, timeout=90) as response, tarfile.open(fileobj=response, mode="r|bz2", bufsize=262144) as archive:
            for position, entry in enumerate(archive):
                if position % 256 == 0:
                    check_space(staged.parent, RESERVE_BYTES)
                if not entry.isfile() or not entry.name.endswith(".rdf"):
                    continue
                with archive.extractfile(entry) as xml:
                    book = parse_book(xml.read())
                if book:
                    key, book_id, title, authors, langs, downloads, record = book
                    groups[key].append((-downloads, book_id))
                    db.execute("INSERT INTO books VALUES (?, ?, ?)", (book_id, downloads, record))
                    db.execute("INSERT INTO search(rowid,title,authors,languages) VALUES (?,?,?,?)",
                               (book_id, title, authors, langs))
        db.execute("CREATE TABLE editions(id INTEGER PRIMARY KEY, work_id INTEGER NOT NULL)")
        for editions in groups.values():
            _, default_id = min(editions)
            db.executemany("INSERT INTO editions VALUES (?, ?)",
                           ((edition_id, default_id) for _, edition_id in editions))
        db.execute("CREATE INDEX editions_by_work ON editions(work_id)")
        db.execute("PRAGMA user_version = 2")
        db.execute("CREATE INDEX popular ON books(downloads DESC, id)")
        count = db.execute("SELECT count(*) FROM books").fetchone()[0]
        if not count:
            raise ValueError("Gutenberg archive contained no importable books")
        db.commit()
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("Gutenberg database failed SQLite validation")
        check_space(staged.parent, RESERVE_BYTES)
    finally:
        db.close()
    print(f"Built {count:,} Gutenberg editions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--if-stale", action="store_true", help="Skip a catalog built within seven days")
    main(if_stale=parser.parse_args().if_stale)
