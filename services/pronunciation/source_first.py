"""Stage reviewed cross-paragraph pronunciation spans with original reader ownership."""

import json
from collections import defaultdict
from contextlib import closing

from plan_first import PLAN, ROOT, default, digest, identity, readonly, records, require
from repair_first import PINS, prompt

GIFT = {
    "en": "But whenever",
    "de": "Doch immer",
    "fr": "Mais chaque",
    "it": "Ma ogni",
    "es": "Pero cada",
}


def stage():
    source = default / "split-audit/verified.jsonl"
    require(
        digest(source.read_bytes()) == PINS["split-audit/verified.jsonl"],
        "Edition drift",
    )
    held = {tuple(r["location"]): r for r in records(PLAN / "holds.jsonl")}
    data = {tuple(r[:4]): r for r in records(source) if tuple(r[:4]) in held}
    with closing(readonly(default)) as db:
        voices = defaultdict(set)
        for l, v in db.execute(
            "select distinct u.lang,j.voice from jobs j join units u on j.unit=u.id where u.kind='passage'"
        ):
            voices[l].add(v)
        existing = {
            (l, t): u
            for u, l, t in db.execute(
                "select id,lang,text from units where kind='passage'"
            )
        }

    def part(loc, a, b):
        text, cs, _, offsets = data[loc][4:]
        require(
            digest(text.encode()) == held[loc]["source_sha"]
            and a < b
            and a in offsets
            and b in offsets,
            "Span drift",
        )
        start, end = [cs[0][2] + offsets.index(i) for i in (a, b)]
        units = [u for _, u, i, j in cs if i < end and start < j]
        return {
            "location": loc,
            "source_sha": held[loc]["source_sha"],
            "chars": [a, b],
            "tokens": [start, end],
            "units": units,
            "display": text[a:b],
        }

    with (ROOT / "source-repairs.jsonl").open("w") as out:
        for loc, r in held.items():
            book, _page, l, _ = loc
            text, _cs, starts, _offsets = data[loc][4:]
            if "link_prose" in r["reasons"]:
                prev = tuple(r["previous"])
                t = data[prev][4]
                start = data[prev][6][-1]
                if book == "the-gift-of-the-magi":
                    start = t.index(GIFT[l], start)
                parts = [
                    part(prev, start, len(t)),
                    part(loc, 0, starts[1] if len(starts) > 1 else len(text)),
                ]
                spoken = prompt(" ".join(x["display"].strip() for x in parts), l)
                reason = (
                    "letter_closing"
                    if book == "jekyll-and-hyde"
                    else "continued_sentence"
                )
            elif "ampersand_word_fusion" in r["reasons"]:
                parts = [part(loc, starts[-1], len(text))]
                require(parts[0]["display"].count("&c") == 2, "Abbreviation drift")
                spoken = prompt(
                    parts[0]["display"]
                    .strip()
                    .replace("&c., &c.", "und so weiter, und so weiter.")
                    .replace("&c, &c.", "et cetera, et cetera."),
                    l,
                )
                reason = "spoken_expansion"
            else:
                continue
            print(
                json.dumps(
                    {
                        "reason": reason,
                        "parts": parts,
                        "text": spoken,
                        "lang": l,
                        "match_unit": existing.get((l, spoken)),
                        "ids": {v: identity(l, v, spoken) for v in sorted(voices[l])},
                        "enqueue": False,
                        "publish": False,
                        "verify_neighbors": True,
                    },
                    ensure_ascii=False,
                ),
                file=out,
            )


if __name__ == "__main__":
    stage()
