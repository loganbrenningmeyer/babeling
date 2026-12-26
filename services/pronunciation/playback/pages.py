"""Published page text from a local folder of catalog releases, as the reader shows it."""

import gzip
import hashlib
import json
import sys
from pathlib import Path

from .units import ROOT

sys.path.insert(0, str(ROOT / "services/api/src"))
SPELLING = ROOT / "services/api/scripts/modern_spelling/core-candidate.jsonl.gz"


def modern(book, panes):
    """Panes in modern spelling where the reader shows it. Joined compounds shift positions."""
    from api.services.catalog_spelling import LAZARILLO, pane_digest, project

    edits = {LAZARILLO[0]: LAZARILLO[1]}
    with gzip.open(SPELLING, "rt", encoding="utf8") as stream:
        for row in map(json.loads, stream):
            if row["book"] == book:
                edits[row["pane_sha"]] = row["edits"]
    out = {}
    for key, pane in panes.items():
        found = edits.get(pane_digest(pane))
        if found:
            links = {"srcToTgt": {}, "tgtToSrc": {}}
            pane = project({"src": pane, "tgt": pane, "align": links}, "src", found)["src"]
        out[key] = pane
    return out


class Releases:
    """Pages by {book: pin}, read from files whose checksums must match."""

    def __init__(self, pins):
        self.root = Path(pins).resolve().parent
        self.pins = json.loads(Path(pins).read_text())

    def read(self, entry):
        data = (self.root / entry["key"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError("Checksum mismatch: " + entry["key"])
        return data

    def panes(self, book):
        """{(lang, page number): pane}. Pages without text are left out."""
        from api.services.catalog_bucket import expand_page

        manifest = json.loads(self.read(self.pins[book]))
        out = {}
        for number, entry in manifest["pages"].items():
            for key, data in expand_page(self.read(entry))["alignments"].items():
                if data:
                    for lang, side in zip(key.split("-"), ("src", "tgt"), strict=True):
                        if out.setdefault((lang, int(number)), data[side]) != data[side]:
                            raise ValueError(f"{book} {number}: pages disagree on {lang}")
        return modern(book, out)
