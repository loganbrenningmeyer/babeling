"""Small deterministic spot check of rendered cuts. ASR differences are review leads."""

import json
import random
import re
from collections import defaultdict
from quality import ROOT, POLICY, query, catalog, digest
from acoustic_first import align


def normalize(s):
    return re.findall(r"[^\W_]+", s.casefold())


def main():
    groups = defaultdict(list)
    for batch, book, lang, voice, page, par, manifest, decisions in query(f"""
    select json_build_array(batch,book,lang,voice,page,par,manifest,decisions->'sentence')
    from audio_quality join audio_selection_head using(batch)
    where policy='{POLICY}' and counts ? 'sentence.verified.automatic_cut'
    order by book,lang,voice,page,par"""):
        raw = (
            ROOT / batch / (catalog.key(book, lang, voice, page) + ".json")
        ).read_bytes()
        if digest(raw) != manifest:
            continue
        for i, d in enumerate(decisions):
            if d[-1] == "automatic_cut":
                groups[lang].append((batch, book, lang, voice, page, par, i))
    rng = random.Random(42)
    with (ROOT / "quality-asr.jsonl").open("w") as f:
        for lang, items in sorted(groups.items()):
            for key in rng.sample(items, min(4, len(items))):
                batch, book, lang, voice, page, par, i = key
                rows = list(
                    query(f"""select mapping from audio_current_selection where batch='{batch}' and
                    book='{book}' and lang='{lang}' and voice='{voice}' and page={page} order by par""")
                )
                idx = next(j for j, r in enumerate(rows) if r["location"][3] == par)
                text = rows[idx]["sentences"][i]["text"]
                data = json.loads(
                    (
                        ROOT / batch / (catalog.key(book, lang, voice, page) + ".json")
                    ).read_bytes()
                )
                sha = data["rows"][idx][len(rows[idx]["words"]) + i]["clips"][0]["sha"]
                heard = align.load().transcribe(
                    str(ROOT / "media" / sha[:2] / (sha + ".m4a")),
                    language=lang,
                    fp16=False,
                )["text"]
                print(
                    json.dumps(
                        [key, text, heard, normalize(text) == normalize(heard)],
                        ensure_ascii=False,
                    ),
                    file=f,
                    flush=True,
                )


if __name__ == "__main__":
    main()
