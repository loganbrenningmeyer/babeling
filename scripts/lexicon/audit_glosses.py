"""Read-only audit of published v3 glosses. Write one JSON line per suspect sense."""

import argparse
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from html import escape
from pathlib import Path

CITATION = re.compile(r'(?:^|[.!?]\s+)(?:c\.\s*)?(?:1\d{3}|20\d\d),\s+[A-ZÀ-Þ][^,\n]{1,90},\s+\S')
QUOTE = re.compile(r'["“«„].{12,}["”»“]')
MARKUP = re.compile(r'\{\{.+?\}\}|\[\[.+?\]\]|</?(?:ref|span|br|div|small|sup)\b[^>]*>', re.I)
NOTICE = re.compile(
    r'définition (?:manquante|à compléter)|definizione mancante|aggiungila tu|'
    r'please (?:add|provide) (?:a |the )?(?:translation|definition)|'
    r'falta (?:la )?definición|bedeutung fehlt|definition needed', re.I
)


def flag(gloss):
    if not gloss.strip():
        return "empty", None
    if MARKUP.search(gloss):
        return "markup", None
    if NOTICE.search(gloss):
        return "editor notice", None
    match = CITATION.search(gloss)
    if match:
        prefix = gloss[:match.start()].strip()
        if not prefix:
            return "citation at start", None
        if QUOTE.search(gloss, match.end() - 1):
            return "dated quotation", prefix
        return "possible citation", None
    return None, None


def audit(path, out):
    counts = Counter()
    total = 0
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] != 3:
            raise ValueError("Expected a v3 dictionary")
        rows = db.execute("SELECT lang, lemma, pos, gloss_lang, source_id, senses_json FROM dict_entries")
        out.mkdir(parents=True, exist_ok=True)
        with (out / "review.jsonl").open("w", encoding="utf8") as stream:
            for lang, lemma, pos, gloss_lang, source_id, raw in rows:
                for sense in json.loads(raw):
                    total += 1
                    gloss = sense["gloss"]
                    reason, candidate = flag(gloss)
                    if reason:
                        counts[reason] += 1
                        record = dict(lang=lang, lemma=lemma, pos=pos, gloss_lang=gloss_lang,
                                      source_id=source_id, ordinal=sense["ordinal"], reason=reason,
                                      gloss=gloss, candidate=candidate)
                        print(json.dumps(record, ensure_ascii=False), file=stream)
    summary = dict(senses=total, flagged=sum(counts.values()), reasons=counts)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
    write_review(out, summary)
    return summary


def write_review(out, summary):
    with (out / "review.jsonl").open(encoding="utf8") as stream:
        records = sorted(map(json.loads, stream), key=lambda r: (not r["candidate"], r["reason"], r["lemma"]))
    with (out / "index.html").open("w", encoding="utf8") as page:
        print("""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>V3 dictionary review</title><style>
body{max-width:850px;margin:4% auto;padding:0 18px;font:17px/1.5 system-ui;color:#223149;background:#faf9f5}
article{background:white;border:1px solid #deddd8;padding:18px;margin:16px 0;overflow-wrap:anywhere}
h2{margin:4px 0;font: bold 26px Georgia}small{color:#495b78}strong{color:#076652}
</style><h1>V3 dictionary review</h1>""", file=page)
        print(f"{summary['flagged']:,} flags across {summary['senses']:,} senses. "
              "Suggestions are for review only. IDs refer to this build.", file=page)
        for record in records:
            r = {k: escape(str(v)) for k, v in record.items()}
            print(f"<article><small>{r['reason'].upper()} · {r['lang']} → {r['gloss_lang']} · "
                  f"source {r['source_id']} · ordinal {r['ordinal']}</small>"
                  f"<h2>{r['lemma']} · {r['pos']}</h2><p>{r['gloss']}</p>", file=page)
            if record["candidate"]:
                print(f"<strong>Suggested gloss · {r['candidate']}</strong>", file=page)
            print("</article>", file=page)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(audit(args.database, args.output))
