"""Immutable public-reader objects. Call only after resolving a published release."""
from functools import lru_cache
import gzip
from hashlib import sha256
import json


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def reverse(data):
    if data is None:
        return None
    links = data["align"]
    return {**data, "src": data["tgt"], "tgt": data["src"],
            "align": {**links, "srcToTgt": links["tgtToSrc"], "tgtToSrc": links["srcToTgt"]}}


def pack_page(book, number, responses, version=1):
    documents, directions, alignments = {}, {}, {}
    for (reading, reference), response in sorted(responses.items()):
        doc = response["document"]
        if (doc["catalog_book_id"] != book or doc["src_lang"] != reading
                or [p["page_number"] for p in doc["pages"]] != [number]
                or documents.setdefault(reading, doc) != doc):
            raise ValueError("Inconsistent public edition")
        key = f"{reading}-{reference}"
        opposite = f"{reference}-{reading}"
        alignment = response["alignment"]
        mirrored = opposite in alignments and reverse(alignments[opposite]) == alignment
        if not mirrored:
            alignments[key] = alignment
        directions[key] = {"text": response["reference"], "reverse": mirrored}
    page = dict(version=1, documents=documents, directions=directions, alignments=alignments)
    if version == 2:
        page = _share(page)
    elif version != 1:
        raise ValueError("Unknown catalog page version")
    return gzip.compress(json.dumps(page, ensure_ascii=False, separators=(",", ":"),
                                    sort_keys=True).encode(), compresslevel=6, mtime=0)


def _share(page):
    """Version 2 keeps each distinct pane and text once and refers to it by position."""
    panes, texts, seen = [], [], {}

    def keep(values, value):
        key = (id(values), json.dumps(value, ensure_ascii=False, sort_keys=True))
        if key not in seen:
            seen[key] = len(values)
            values.append(value)
        return seen[key]

    alignments = {key: data and {**data, "src": keep(panes, data["src"]), "tgt": keep(panes, data["tgt"])}
                  for key, data in page["alignments"].items()}
    directions = {key: {**view, "text": keep(texts, view["text"])}
                  for key, view in page["directions"].items()}
    return {**page, "version": 2, "panes": panes, "texts": texts,
            "alignments": alignments, "directions": directions}


def expand_page(blob):
    """A page object in the version 1 layout, whichever version was stored."""
    page = json.loads(gzip.decompress(blob))
    if page["version"] == 1:
        return page
    if page["version"] != 2:
        raise ValueError("Unknown catalog page version")
    panes, texts = page.pop("panes"), page.pop("texts")

    def get(values, index):
        if type(index) is not int or index < 0:
            raise ValueError("Bad catalog page reference")
        return values[index]

    for data in page["alignments"].values():
        if data:
            data.update(src=get(panes, data["src"]), tgt=get(panes, data["tgt"]))
    for view in page["directions"].values():
        view["text"] = get(texts, view["text"])
    page["version"] = 1
    return page


def _decode(blob, book, number, reading):
    page = expand_page(blob)
    doc = page["documents"][reading]
    if (page["version"] != 1 or doc["catalog_book_id"] != book or doc["src_lang"] != reading
            or [p["page_number"] for p in doc["pages"]] != [number]):
        raise ValueError("Wrong catalog page")
    return page, doc


def read_page(blob, book, number, reading, reference):
    page, doc = _decode(blob, book, number, reading)
    key = f"{reading}-{reference}"
    direction = page["directions"][key]
    data = (reverse(page["alignments"][f"{reference}-{reading}"]) if direction["reverse"]
            else page["alignments"][key])
    return dict(document=doc, reference=direction["text"], alignment=data)


def verified_get(client, bucket, entry):
    body = client.get_object(Bucket=bucket, Key=entry["key"])["Body"]
    try:
        data = body.read()
    finally:
        body.close()
    if digest(data) != entry["sha256"]:
        raise ValueError("Catalog object checksum mismatch")
    return data


class PublicRelease:
    """Read a pinned release using a trusted server-side manifest pointer."""

    def __init__(self, client, bucket, pointer, book):
        self.client = client
        self.bucket = bucket
        self.book = book
        self.manifest = json.loads(verified_get(client, bucket, pointer))
        if self.manifest["version"] != 1 or self.manifest["book"] != book:
            raise ValueError("Wrong catalog release")

    @lru_cache(maxsize=64)
    def _page_blob(self, number):
        entry = self.manifest["pages"][str(number)]
        return verified_get(self.client, self.bucket, entry)

    def page(self, number, reading, reference):
        blob = self._page_blob(number)
        return read_page(blob, self.book, number, reading, reference)

    def document(self, number, reading):
        return _decode(self._page_blob(number), self.book, number, reading)[1]

    def image(self, reading, image_id):
        entry = self.manifest["images"][f"{reading}/{image_id}"]
        return verified_get(self.client, self.bucket, entry)

    def cover(self):
        return verified_get(self.client, self.bucket, self.manifest["images"]["cover"])
