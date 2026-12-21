"""Bake local Arabic audition clips. No provider key or synthesis endpoint is exposed to the browser."""

import argparse
import base64
import hashlib
import json
import os
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from api.routes.arabic_demo import SAMPLES, sample_cards
from api.routes.pronounce import extract_word
from api.routes.reader_dictionary import PreviewPage, PreviewPane, reader_preview
from babeling_nlp.arabic_pronunciation import compatible, resolve

PREFIX = "الكلمة: "
OUT = Path("work/arabic-audio")
VOICES = ["aseel", "taym", "jad"]
# References are explicit comparison targets, never injected into the dictionary ranker.
# name, passage, index, category, label, vocalization, IPA, spaced Speechify phones
CASES = [
    ("went", "market", 0, "Same spelling", "Went", "ذَهَبَ", "ða.ha.ba", "ð a h a b a"),
    ("gold", "market", 13, "Same spelling", "Gold", "ذَهَب", "ða.hab", "ð a h a b"),
    ("flag", "flag", 0, "Same spelling", "Flag", "عَلَم", "ʕa.lam", "ʕ a l a m"),
    ("science", "science", 0, "Same spelling", "Science", "عِلْم", "ʕilm", "ʕ i l m"),
    (
        "taught",
        "taught",
        0,
        "Same spelling",
        "Taught",
        "عَلَّمَ",
        "ʕal.la.ma",
        "ʕ a l l a m a",
    ),
    ("books", "books", 0, "Same spelling", "Books", "كُتُب", "ku.tub", "k u t u b"),
    ("wrote", "wrote", 0, "Same spelling", "Wrote", "كَتَبَ", "ka.ta.ba", "k a t a b a"),
    (
        "book",
        "garden",
        32,
        "Word forms",
        "The book",
        "الْكِتَاب",
        "al.ki.taːb",
        "a l k i t aː b",
    ),
    ("sun", "garden", 6, "Word forms", "The sun", "الشَّمْس", "aʃ.ʃams", "a ʃ ʃ a m s"),
    (
        "her-book",
        "sample",
        9,
        "Word forms",
        "Her book",
        "كِتَابَهَا",
        "ki.taː.ba.haː",
        "k i t aː b a h aː",
    ),
    (
        "gave",
        "sample",
        8,
        "Word forms",
        "She gave me",
        "أَعْطَتْنِي",
        "ʔaʕ.tˤat.niː",
        "ʔ a ʕ t a t n iː",
    ),
    ("door", "garden", 2, "Word forms", "Door", "بَاب", "baːb", "b aː b"),
    ("sami", "market", 1, "Names & time", "Sami", "سَامِي", "saː.miː", "s aː m iː"),
    ("layla", "sample", 1, "Names & time", "Layla", "لَيْلَى", "laj.laː", "l a j l aː"),
    (
        "train",
        "sample",
        17,
        "Names & time",
        "Train · 12:30",
        "قِطَار",
        "qi.tˤaːr",
        "q i t aː r",
    ),
]
# Controlled pairs isolate the role of the English alignment.
PAIRS = {
    "flag": (
        "رفع الطفل علم بلاده.",
        "علم",
        "The child raised the flag of his country.",
        "flag",
    ),
    "science": (
        "الفيزياء علم طبيعي.",
        "علم",
        "Physics is a natural science.",
        "science",
    ),
    "taught": (
        "علم المعلم الأطفال القراءة.",
        "علم",
        "The teacher taught the children to read.",
        "taught",
    ),
    "wrote": ("كتب سامي رسالة قصيرة.", "كتب", "Sami wrote a short letter.", "wrote"),
    "books": (
        "على الطاولة كتب كثيرة.",
        "كتب",
        "There are many books on the table.",
        "books",
    ),
}


def examples():
    db = sqlite3.connect("file:work/arabic-reader/evidence/ar.sqlite?mode=ro", uri=True)
    cards = {}
    for slug, name, i, category, label, ref, ipa, phones in CASES:
        if name in PAIRS:
            sentence, word, translation, aligned = PAIRS[name]
            before, after = sentence.split(word, 1)

            def pane(token):
                return PreviewPane(words=[token], spaces=[""])

            preview = reader_preview(
                PreviewPage(
                    study=pane(word),
                    translation=pane(aligned),
                    links={0: [0]},
                    groups={},
                ),
                "ar",
                "en",
            )["words"][0]
        else:
            page = json.loads((SAMPLES / (name + ".json")).read_text())
            if name not in cards:
                cards[name] = sample_cards(name)["ar"]["words"]
            preview = cards[name][i]
            src, tgt = page["src"], page["tgt"]
            sid = src["sentIds"][i]

            def span(p, lo, hi, sid=sid):
                return "".join(
                    p["words"][j] + p["spaces"][j]
                    for j in range(lo, hi)
                    if p["sentIds"][j] == sid
                )

            word = src["words"][i]
            before = span(src, 0, i).lstrip()
            after = (src["spaces"][i] + span(src, i + 1, len(src["words"]))).rstrip()
            translation = span(tgt, 0, len(tgt["words"])).strip()
            aligned = " ".join(
                tgt["words"][j] for j in sorted(page["align"]["srcToTgt"][str(i)])
            )
        result = resolve(db, word, preview)
        if not compatible(word, ref):
            raise ValueError(slug)
        print(slug, word, aligned, result, flush=True)
        if result and (result["vocalized"] != ref or result["ipa"] not in (None, ipa)):
            raise ValueError((slug, result, ref, ipa))
        yield {
            "slug": slug,
            "category": category,
            "label": label,
            "word": word,
            "before": before,
            "after": after,
            "translation": translation,
            "aligned": aligned,
            "passage": name if name not in PAIRS else "controlled",
            "result": result,
            "vocalized": result["vocalized"] if result else ref,
            "ipa": (result and result["ipa"]) or ipa,
            "phones": phones,
            "approximate": "tˤ" in ipa,
            "meanings": [
                {"pos": m["pos"], "gloss": m["gloss"]} for m in preview["meanings"][:2]
            ]
            if preview
            else [],
        }
    db.close()


def jobs(rows):
    requests_by_id = {}
    for row in rows:
        row["clips"] = {}
        for scope in ["word", "sentence", "reader"]:
            for method in ["plain", "vowels", "ipa"]:
                text = row["vocalized"] if method == "vowels" else row["word"]
                if scope == "sentence":
                    text = row["before"] + text + row["after"]
                if scope == "reader":
                    text = PREFIX + text + "."
                for voice in VOICES:
                    payload = {
                        "voice_id": voice,
                        "model": "simba-3.5",
                        "language": "ar-AE",
                        "audio_format": "wav" if scope == "reader" else "mp3",
                        "input": text,
                    }
                    if method == "ipa":
                        payload["pronunciations"] = [
                            {"text": row["word"], "ipa": row["phones"]}
                        ]
                    key = hashlib.sha256(
                        json.dumps(payload, sort_keys=True).encode()
                    ).hexdigest()[:24]
                    row["clips"][f"{scope}-{voice}-{method}"] = key
                    requests_by_id[key] = payload
    return requests_by_id


def reader_audio(data, payload):
    # Some pauses contain a low-level click which splits one gap into two.
    # Require a unique silence interval even on the second pass.
    for threshold in (-55, -45):
        result = extract_word(
            data, PREFIX, payload["input"][len(PREFIX) : -1], silence_db=threshold
        )
        if result:
            return result[0]
    raise ValueError("No clean pause for " + payload["input"])


def synth(item):
    key, payload = item
    file = OUT / (key + ".mp3")
    if file.exists():
        return
    cached = OUT / (key + ".json")
    if cached.exists():
        file.write_bytes(reader_audio(json.loads(cached.read_text()), payload))
        return
    for attempt in range(4):
        try:
            r = requests.post(
                "https://api.speechify.ai/v1/audio/speech",
                headers={"Authorization": "Bearer " + os.environ["SPEECHIFY_API_KEY"]},
                json=payload,
                timeout=(5, 35),
            )
            if r.ok:
                if payload["audio_format"] == "wav":
                    cached.write_bytes(r.content)
                    data = reader_audio(r.json(), payload)
                else:
                    data = base64.b64decode(r.json()["audio_data"], validate=True)
                if len(data) < 500:
                    raise ValueError("short clip")
                file.write_bytes(data)
                return
            if r.status_code not in (429, 500, 502, 503, 504):
                print(key, r.status_code, r.text[:195], flush=True)
                return
        except ValueError as exc:
            print(key, str(exc), flush=True)
            return
        except requests.RequestException:
            pass
        time.sleep(2**attempt)
    print("Failed", key, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--generate", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    rows = list(examples())
    tasks = jobs(rows)
    (OUT / "requests.json").write_text(json.dumps(tasks, ensure_ascii=False, indent=2))
    if args.generate:
        with ThreadPoolExecutor(1) as pool:
            list(pool.map(synth, tasks.items()))
        missing = [k for k in tasks if not (OUT / (k + ".mp3")).exists()]
        print("Missing", len(missing), "of", len(tasks))
        if missing:
            raise SystemExit(
                "Some recordings unavailable. Re-run to retry only missing requests."
            )
        tmp = OUT / "index.partial"
        tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=2))
        tmp.replace(OUT / "index.json")
