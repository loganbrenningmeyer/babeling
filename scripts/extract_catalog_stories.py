"""Build standalone reader bundles from pinned local catalog mirrors, without inference."""

import gzip
import hashlib
import json
import mimetypes
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "work/story-port/bundles"
RELEASE = ROOT / "work/release20b/live"
LANGS = ["de", "en", "es", "fr", "it"]


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True))


def require(condition, *message):
    if not condition:
        raise ValueError(message)


def verified(root, entry):
    path = root / entry["key"].replace("copies/2026-12-12-01/", "2026-12-12/", 1)
    require(path.resolve().is_relative_to(root.resolve()), path)
    data = path.read_bytes()
    require(digest(data) == entry["sha256"], path)
    return data


def parent(book):
    path = RELEASE / "pins" / f"{book}.json"
    pin = read(path)["pin"] if path.exists() else read(RELEASE / "baseline.json")[book]
    root = next(
        r
        for r in (Path.home() / "Documents/Babeling Catalog", RELEASE / "mirror")
        if (r / pin["key"]).exists()
    )
    manifest = json.loads(verified(root, pin))
    require(manifest["book"] == book, book)
    return root, pin, manifest


def clip(pane, start, end):
    """Slice complete paragraphs. All token, sentence and paragraph indices are page-local."""
    lo = pane["parToWordIds"][str(start)][0]
    hi = pane["parToWordIds"][str(end - 1)][-1] + 1
    first = pane["sentIds"][lo]
    last = pane["sentIds"][hi - 1] + 1
    result = {k: pane[k][lo:hi] for k in ("words", "spaces")}
    if hi < len(pane["words"]):
        result["spaces"][-1] = ""
    for k, offset in [("sentIds", first), ("parIds", start)]:
        result[k] = [i - offset for i in pane[k][lo:hi]]
    for k, a, b, offset in [
        ("parToWordIds", start, end, lo),
        ("parToSentIds", start, end, first),
        ("sentToWordIds", first, last, lo),
    ]:
        result[k] = {
            str(i - a): [j - offset for j in pane[k][str(i)]] for i in range(a, b)
        }
    result["sentToParIds"] = {
        str(i - first): pane["sentToParIds"][str(i)] - start for i in range(first, last)
    }
    return result, range(lo, hi)


def links(mapping, left, right):
    result = {}
    for i, js in mapping.items():
        require(
            all((int(i) in left) == (j in right) for j in js),
            "link crosses story boundary",
            i,
            js,
        )
        if int(i) in left:
            result[str(int(i) - left.start)] = [j - right.start for j in js]
    return result


def paragraphs(pane, text):
    out = []
    for i, paragraph in enumerate(text.split("\n\n")):
        sentences = []
        remaining = paragraph
        for sid in pane["parToSentIds"][str(i)]:
            ids = pane["sentToWordIds"][str(sid)]
            words = "".join(pane["words"][j] + pane["spaces"][j] for j in ids).strip()
            length = len("".join(words.split()))
            boundary = [j for j, ch in enumerate(remaining) if not ch.isspace()][
                length - 1
            ] + 1
            original, remaining = remaining[:boundary], remaining[boundary:].lstrip()
            require(
                "".join(original.split()) == "".join(words.split()), words, original
            )
            sentences.append({"sent_id": sid, "target": original})
        require(not remaining, remaining)
        # The SQL importer joins targets with spaces. Store the exact paragraph as
        # one import chunk when punctuation spans a zero-space sentence boundary.
        # All reader sentence IDs and indices come from the separate alignment files.
        if " ".join(s["target"] for s in sentences) != paragraph:
            sentences = [{"sent_id": sentences[0]["sent_id"], "target": paragraph}]
        out.append({"par_id": i, "sentences": sentences})
    return {"paragraphs": out}


def extract(slug, title, book, x, y, *cut):
    root, pin, m = parent(book)
    out = OUT / slug
    (out / "complete.json").unlink(missing_ok=True)
    pages = []
    images = {}
    refs = []
    titles = {}
    pairs = list(combinations(LANGS, 2))
    for i, n in enumerate(range(x, y + 1), 1):
        raw = json.loads(gzip.decompress(verified(root, m["pages"][str(n)])))
        docs = raw["documents"]
        src = docs["en"]["original_lang"]
        doc = docs[src]
        q = doc["pages"][0]
        require(doc["catalog_book_id"] == book and q["page_number"] == n, book, n)
        panes = {}
        ranges = {}
        folder = out / "pages" / f"{i:05}"
        start = cut[0] if cut and n == x else 0
        end = (
            cut[1]
            if cut and n == y
            else sum(b["block_type"] == "text" for b in q["blocks"])
        )
        for a, b in pairs:
            k = f"{a}-{b}"
            data = raw["alignments"][k]
            require(
                data["readerAlignmentVersion"] == 5
                and raw["directions"][f"{b}-{a}"]["reverse"],
                book,
                n,
                k,
            )
            for l, side in [(a, "src"), (b, "tgt")]:
                require(panes.setdefault(l, data[side]) == data[side], book, n, l)
        for l, v in panes.items():
            pieces = {
                d["text"] for k, d in raw["directions"].items() if k.endswith("-" + l)
            }
            require(len(pieces) == 1, n, l)
            text = "\n\n".join(pieces.pop().split("\n\n")[start:end])
            panes[l], ranges[l] = clip(v, start, end)
            if i == 1:
                titles[l] = text.split("\n\n")[int(bool(cut))].rstrip(".")
            save(folder / f"{l}.json", paragraphs(panes[l], text))
        for a, b in pairs:
            k = f"{a}-{b}"
            old = raw["alignments"][k]
            maps = old["align"]
            data = dict(
                old,
                src=panes[a],
                tgt=panes[b],
                align={
                    "srcToTgt": links(maps["srcToTgt"], ranges[a], ranges[b]),
                    "tgtToSrc": links(maps["tgtToSrc"], ranges[b], ranges[a]),
                },
            )
            if not cut:
                require(data == old, book, n, k)
            save(folder / f"{k}.json", data)
        blocks = []
        par = -1
        for block in q["blocks"]:
            display = dict(block["display"] or {})
            for mark in display.pop("printReferences", []):
                if start <= mark["paragraph"] < end:
                    refs.append(
                        {
                            "page": i,
                            "label": mark["label"],
                            "kind": mark["source"],
                            "paragraph": mark["paragraph"] - start,
                            "sentence": mark["sentence"],
                            "within": mark["sourceOffset"],
                            "scan": mark.get("scan"),
                        }
                    )
            if block["block_type"] == "text":
                par += 1
            if not start <= par < end and not (par == -1 and start == 0):
                continue
            item = {
                "type": block["block_type"],
                "tag": block["tag"],
                "text": block["text"],
                "alt": block["alt"],
                "display": display or None,
            }
            if item["type"] == "image":
                key = str(block["document_image_id"])
                asset = verified(root, m["images"][src + "/" + key])
                mime = next(
                    z["media_type"] for z in doc["images"] if str(z["id"]) == key
                )
                images[key] = (
                    "images/" + digest(asset) + mimetypes.guess_extension(mime)
                )
                (out / "images").mkdir(exist_ok=True, parents=True)
                (out / images[key]).write_bytes(asset)
                item["image_key"] = key
            blocks.append(item)
        pages.append(
            {
                "catalog_pages": [i],
                "section_key": slug,
                "section": title,
                "blocks": blocks,
            }
        )
    if book == "cuore":
        # Diary dates stay on the page, outside the catalog display title.
        titles = {
            lang: name.split(" (")[0].split(" 1,")[0] for lang, name in titles.items()
        }
    if slug == "le-petit-chaperon-rouge":
        titles["de"] = "Rotkäppchen"
    titles[src] = title
    origin = {"book": book, "pin": pin, "first": x, "last": y, "paragraph_cut": cut}
    layout = {
        "pages": pages,
        "images": images,
        "title": title,
        "author": doc["author"],
        "pagination": {"sections": {slug: refs}},
        "origin": origin,
    }
    layout["page_hashes"] = {
        str(path.relative_to(out)): digest(path.read_bytes())
        for path in sorted((out / "pages").glob("*/*.json"))
    }
    signature = digest(json.dumps(layout, sort_keys=True).encode())
    save(out / "layout.json", dict(layout, sha256=signature))
    manifest = {
        "signature": signature,
        "source": src,
        "languages": LANGS,
        "pairs": pairs,
        "pages": len(pages),
        "source_layout": "layout.json",
        "source_file_sha256": signature,
        "origin": origin,
    }
    save(out / "manifest.json", manifest)
    save(out / "complete.json", manifest)
    return {
        "id": slug,
        "title": title,
        "titles": titles,
        "author": doc["author"],
        "source": src,
        "file": slug + ".epub",
        "genres": ["Short stories"],
        "origin": origin,
    }


if __name__ == "__main__":
    entries = [
        extract(*row) for row in read(Path(__file__).with_name("story_ranges.json"))
    ]
    save(OUT.parent / "catalog.json", entries)
