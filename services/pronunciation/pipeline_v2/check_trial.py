"""Screen returned rehearsal WAVs with local Whisper. Similarity is a review signal only."""

import argparse
import json
import sqlite3
import time
import unicodedata
import wave
from contextlib import closing
from difflib import SequenceMatcher
from pathlib import Path

import torch
import whisper


def normalized(text):
    return "".join(
        c for c in unicodedata.normalize("NFKD", text.casefold()) if c.isalnum()
    )


def scan(folder, model):
    for db in sorted(folder.glob("*/trial.db")):
        with closing(
            sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
        ) as conn:
            rows = conn.execute("""select r.lang,r.voice,s.step,r.prompt,a.lease,a.reason,a.number
             from request r join attempt a on a.request=r.id join sample s on s.id=r.id
             where a.reason is not null order by a.rowid""").fetchall()
        for lang, v, step, text, lease, reason, n in rows:
            dest = db.parent / (lease + ".json")
            if dest.exists():
                continue
            path = dest.with_suffix(".wav")
            with wave.open(str(path)) as f:
                seconds = f.getnframes() / f.getframerate()
            heard = model.transcribe(
                str(path),
                language=lang,
                fp16=False,
                temperature=0,
                condition_on_previous_text=False,
            )["text"].strip()
            a, b = normalized(text), normalized(heard)
            score = round(SequenceMatcher(None, a, b, autojunk=False).ratio(), 3)
            record = {
                "lang": lang,
                "voice": v,
                "step": step,
                "attempt": n,
                "text": text,
                "heard": heard,
                "seconds": round(seconds, 3),
                "similarity": score,
                "rejection": reason,
                "lease": lease,
            }
            tmp = dest.with_suffix(".tmp")
            tmp.write_text(json.dumps(record, ensure_ascii=False))
            tmp.replace(dest)
            print(lang, step, v, score, reason, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--follow", action="store_true")
    args = p.parse_args()
    torch.set_num_threads(4)
    model = whisper.load_model(
        str(Path.home() / ".cache/whisper/small.pt"), device="cpu"
    )
    while True:
        scan(args.folder, model)
        if not args.follow or (args.folder / "stop-screen").exists():
            break
        time.sleep(2)
