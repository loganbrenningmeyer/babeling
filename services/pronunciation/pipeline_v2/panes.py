"""Export reader panes for translations that have no published edition yet.

Words and sentences come from the publisher's own new_pane function, so the
token positions match what the reader will receive. Edition and build are
prepublication labels. Publishing must re-key the unit hashes.

Needs the babeling environment (spaCy, BinaryAlign tokenizers, pt model):
    PYTHONPATH=../../work/portuguese-reader/deps \\
      python -m pipeline_v2.panes QUEUE_DIRECTORY
"""

import hashlib
import inspect
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from prepare import root

from .reuse_keys import key

sys.path[:0] = [str(root / "scripts"), str(root / "services/api/src")]


def page_record(row, edition, lang, texts, exporter, labels):
    """One reader pane, plus the slots whose prepared text no longer matches it."""
    slots = [
        [p["par_id"], s["sent_id"]] for p in row["paragraphs"] for s in p["sentences"]
    ]
    # A tokenizer that drops text (verse line breaks) makes positions on the
    # whole page unreliable. Keep the page queued, but bind none of it.
    segmenter = exporter.get_segmenter(lang)
    lossy = False
    safe = {"paragraphs": []}
    for p in edition["paragraphs"]:
        sentences = []
        for x in p["sentences"]:
            text = x["target"].strip()
            words, gaps = exporter.pane_tokens(segmenter, text)
            if "".join(a + b for a, b in zip(words, gaps)) != text:
                lossy = True
                x = x | {"target": " ".join(text.split())}
            sentences.append(x)
        safe["paragraphs"].append(p | {"sentences": sentences})
    pane = exporter.new_pane(safe, slots, lang)
    sids, pars, held, start = [], [], {}, 0
    for (par, sid), end in zip(slots, pane["ends"], strict=True):
        sids += [sid] * (end - start)
        pars += [par] * (end - start)
        loc = f"{row['book']}:{row['page']}:{par}:{sid}"
        text = "".join(
            pane["words"][i] + pane["spaces"][i] for i in range(start, end)
        ).strip()
        # Trailing space never moves a character position. Anything else does.
        if lossy or (texts.get(loc) or "").rstrip() != text:
            held[loc] = {
                "reason": "tokenizer_loses_text" if lossy else "text_differs",
                "prepared": texts.get(loc),
                "reader": text,
            }
        start = end
    record = {
        "edition": labels[0],
        "build": labels[1],
        "book": row["book"],
        "lang": lang,
        "page": row["page"],
        "words": pane["words"],
        "spaces": pane["spaces"],
        "sentIds": sids,
        "parIds": pars,
        "held": sorted(held),
    }
    return record, held


def export(queue):
    import export_catalog_gpu as exporter
    import spacy

    with closing(
        sqlite3.connect((queue / "queue.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        rows = db.execute("select lang,location,text from sentence").fetchall()
    out = queue / "reader-panes"
    out.mkdir(exist_ok=True)
    report = {}
    tmp = out / "panes.tmp"
    with tmp.open("w") as stream:
        for lang in sorted({r[0] for r in rows}):
            texts = {loc: text for l, loc, text in rows if l == lang}
            base = root / "work" / ("catalog-portuguese" if lang == "pt" else "catalog-eight")
            data = (base / "full/plan.jsonl").read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            if sha != json.loads((base / "full/manifest.json").read_text())["sha256"]:
                raise ValueError("Translation plan drift")
            segmenter = exporter.get_segmenter(lang)
            model = getattr(getattr(segmenter, "nlp", None), "meta", {}).get("version")
            labels = (
                "unpublished-" + sha,
                "prepublication-"
                + key(
                    inspect.getsource(sys.modules[type(segmenter).__module__]),
                    spacy.__version__,
                    model,
                ),
            )
            pages = {(l.split(":")[0], int(l.split(":")[1])) for l in texts}
            held = {}
            found = 0
            for row in map(json.loads, data.splitlines()):
                if (row["book"], row["page"]) not in pages:
                    continue
                found += 1
                path = base / "editions" / row["book"] / "pages" / f"{row['page']:05}" / f"{lang}.json"
                record, differs = page_record(
                    row, json.loads(path.read_text()), lang, texts, exporter, labels
                )
                held |= differs
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            if found != len(pages):
                raise ValueError("Missing pages " + lang)
            report[lang] = {"pages": found, "sentences": len(texts), "held": held}
            print(lang, found, "pages", len(held), "held", flush=True)
    tmp.replace(out / "panes.jsonl")
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    return out / "panes.jsonl"


if __name__ == "__main__":
    print(export(Path(sys.argv[1]).resolve()))
