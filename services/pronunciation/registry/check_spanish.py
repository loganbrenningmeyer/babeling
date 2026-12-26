"""Stage corrected Spanish word and whole-sentence media outside the registry."""

import json
import os
import sqlite3

import process_selection as p
import quality
from integrate_campaign import dump, folder, lines

import fleet
import sentence_queue as q
from local_repair import sha
from repair_first import require
from repair_spanish import prepare, root


def check():
    prepare()
    os.environ["B4_MFA_LOCAL_ONLY"] = "1"
    stores = {"repair189": root / "masters"}
    p.init_words(stores, root)
    quality.ROOT = root
    p.provider = p.mfa_provider.Provider(root, stores)
    p.recipe = "repair189"
    p.db = sqlite3.connect(":memory:")
    p.db.execute("create table clip(id text primary key, body text)")
    p.texts = {}
    rows = {
        r["voice"]: r
        for r in lines(folder / "source.jsonl")
        if r["location"] == ["lazarillo", 35, "es", 3]
    }
    todo = []
    records = []
    for kind in ("word", "passage"):
        path = root / kind
        raw = (path / "repair.json").read_bytes()
        for v, k, ref, t in json.loads(raw)["items"]:
            r = rows[v]
            (w,) = [w for w in r["words"] if w["tokens"] == [311, 312]]
            if kind == "word":
                require(w["text"] == "êbase", "source")
                w["text"] = "Íbase"
            text = "Íbase" if kind == "word" else t
            require(k == q.identity("es", v, text), "identity")
            rec = json.loads((path / "audio" / (k + ".json")).read_bytes())
            b, i = rec["batch"], rec["index"]
            wav = (path / "audio" / (k + ".wav")).read_bytes()
            require(
                rec["pin"] == sha(raw)
                and rec["sha"] == sha(wav)
                and b["keys"][i] == [v, k]
                and b["kind"] == kind
                and not b["bad"][i]
                and b["non_streaming"]
                and not b["options"].get("split")
                and b["model"] == "1.7B",
                "receipt",
            )
            why, audio, seconds = fleet.checked(wav, kind, t)
            require(
                not why
                and (
                    kind == "word"
                    or seconds < min(575, round(95 + 1.55 * len(t))) / 12.5 - 0.15
                ),
                why or "limit",
            )
            h = sha(audio)
            fleet.save(stores["repair189"] / h[:2] / h[2:4] / (h + ".flac"), audio)
            take = ("repair189", k, h)
            p.voices[take] = v
            p.texts[take] = text
            if kind == "passage":
                todo.append((take, v, text))
            records.append(
                {
                    "id": k,
                    "voice": v,
                    "reference": ref,
                    "kind": kind,
                    "text": text,
                    "seconds": seconds,
                    "location": r["location"],
                    "tokens": [311, 312 if kind == "word" else 369],
                    "take": take,
                    "old_word": w["take"],
                }
            )
    print("technical", len(records), flush=True)
    p.provider.prepare(todo)
    for x in records:
        word = x["kind"] == "word"
        item = {
            "tokens": x["tokens"],
            "text": x["text"],
            "state": "process",
            "take": x["take"],
            "timeline": p.MFA,
        }
        clip = p.clip_for(rows[x["voice"]], item, word)
        status, reason = quality.assess(
            item, {"clips": [clip]}, "word" if word else "sentence"
        )
        require(status == "verified" and clip["tokens"][0] == [311, 312], reason)
        x.update(clip=clip)
    dump(root / "staged.jsonl", records)
    print("verified", len(records))


if __name__ == "__main__":
    os.umask(0o077)
    check()
