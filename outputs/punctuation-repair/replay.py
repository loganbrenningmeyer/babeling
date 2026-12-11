"""Replay the local spaCy sentence model on every released source paragraph."""
import argparse
import json
from collections import Counter
from pathlib import Path
from binaryalign.tokenization.segmenter import Segmenter, _repair_sentence_starts

OUT = Path(__file__).resolve().parent
release = json.loads(Path("work/catalog-parser-backfill-v2/production-staging/release-selection.json").read_text())
totals = Counter()
parser = argparse.ArgumentParser()
parser.add_argument("--language", choices=["fr", "it", "de", "en", "es"])
args = parser.parse_args()
for lang in ([args.language] if args.language else ("fr", "it", "de", "en", "es")):
    nlp = Segmenter(lang).nlp
    stats = Counter()
    for book in (r for r in release if r["source"] == lang):
        root = Path(book["bundle"])
        paragraphs = []
        for layout in json.loads((root/"layout.json").read_text())["pages"]:
            raw = "\n\n".join(b["text"] for b in layout["blocks"] if b["type"]=="text" and b["text"].strip())
            positions = [i for i,c in enumerate(raw) if not c.isspace()]
            flat = "".join(raw.split())
            cursor = 0
            for page in layout["catalog_pages"]:
                for p in json.loads((root/"pages"/f"{page:05}"/(lang+".json")).read_text())["paragraphs"]:
                    line = "".join("".join(s["target"].split()) for s in p["sentences"])
                    i = flat.index(line,cursor)
                    cursor = i + len(line)
                    paragraphs.append(raw[positions[i]:positions[cursor-1]+1])
        # Include the production morphology for the two colon rules.
        disable = ["ner"] if lang in {"it","de"} else [p for p in nlp.pipe_names if p not in {"tok2vec","senter"}]
        for doc in nlp.pipe(paragraphs,disable=disable):
            text = doc.text
            spans = [s for s in doc.sents if s.text.strip()]
            raw_starts = [s.start_char + len(s.text)-len(s.text.lstrip()) for s in spans]
            old = {i for i in raw_starts if not(i and text[i-1].isalpha() and text[i:i+1]=="-" and text[i+1:i+2].isalpha())}
            verbs = [t.idx for t in doc if "Fin" in t.morph.get("VerbForm")] if lang in {"it","de"} and ":" in text else []
            new = _repair_sentence_starts(text,raw_starts,lang,verbs)
            assert set(new) <= old and new[0] == raw_starts[0]
            assert "".join(text.split()) == "".join("".join(text[a:b].split()) for a,b in zip(new,new[1:]+[len(text)]))
            stats["previous_boundaries"] += len(old) - 1
            stats["remaining_boundaries"] += len(new) - 1
            stats["paragraphs"] += 1
            for i in old-set(new):
                a = text[:i].rstrip()[-1]
                kind = {";":"semicolon",",":"comma",":":"colon",".":"ellipsis","-":"hyphen","’":"elision","'":"elision"}.get(a,"other")
                if text[i] in "»«“”" and kind in {"other","ellipsis"}:
                    kind = "closing quote"
                elif kind == "other" and a in "—«»„“¿¡":
                    kind = "opening mark"
                stats[kind] += 1
        stats["books"] += 1
    print(lang,dict(stats),flush=True)
    totals.update(stats)
print("all",dict(totals),flush=True)
