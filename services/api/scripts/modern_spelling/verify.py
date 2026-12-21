"""Run against the local object mirror with the same pins used by the reader."""

import gzip
import json
import os
from pathlib import Path

from api.services.catalog_bucket import PublicRelease, digest, reverse
from api.services.catalog_spelling import pane_digest, project
from api.services.catalog_storage import _Mirror
from publish import MANIFEST


def verify(root, pins):
    client = _Mirror(root)
    checked = 0
    releases = {}
    with gzip.open(MANIFEST, "rt", encoding="utf8") as f:
        for row in map(json.loads, f):
            book, n, lang = row["book"], row["page"], row["lang"]
            pin = pins[book]
            assert pin["sha256"] == row["release_sha"]
            if book not in releases:
                releases[book] = PublicRelease(client, "mirror", pin, book)
            blob = releases[book]._page_blob(n)
            assert digest(blob) == row["page_sha"]
            page = json.loads(gzip.decompress(blob))
            doc = page["documents"][lang]
            assert doc["document_id"] == row["document"]
            assert doc["pages"][0]["id"] == row["page_id"]
            assert digest(doc["pages"][0]["src_text"].encode()) == row["text_sha"]
            pairs = 0
            for key, data in page["alignments"].items():
                if lang not in key.split("-"):
                    continue
                if key.split("-")[1] == lang:
                    data = reverse(data)
                assert pane_digest(data["src"]) == row["pane_sha"]
                view = project(data, "src", row["edits"])
                assert view is not data and reverse(view) == project(
                    reverse(data), "tgt", row["edits"]
                )
                pane = view["src"]
                ids = list(range(len(pane["words"])))
                for mapping, field in (
                    ("parToWordIds", "parIds"),
                    ("sentToWordIds", "sentIds"),
                ):
                    groups = pane[mapping]
                    assert sorted(i for group in groups.values() for i in group) == ids
                    assert all(
                        pane[field][i] == int(k)
                        for k, group in groups.items()
                        for i in group
                    )
                for name, src, tgt in (
                    ("srcToTgt", "src", "tgt"),
                    ("tgtToSrc", "tgt", "src"),
                ):
                    for i, links in view["align"][name].items():
                        assert 0 <= int(i) < len(view[src]["words"])
                        assert all(0 <= j < len(view[tgt]["words"]) for j in links)
                pairs += 1
            assert pairs == 4, (book, n)
            checked += pairs
    assert checked == 25660
    print("Verified", checked, "page pairs in both directions")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Verification requires assertions")
    verify(
        Path(os.environ["BABELING_CATALOG_MIRROR"]),
        json.loads(os.environ["CATALOG_BUCKET_RELEASES"]),
    )
