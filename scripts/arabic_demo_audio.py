"""Cache Aseel clips for fixed local reader examples using the live reader API code."""

import json
import time
from pathlib import Path

from api.routes.arabic_demo import SAMPLES, clip_key, sample_cards
from api.routes.pronounce import pronounce
from api.schemas.pronounce import PronounceRequest
from fastapi import HTTPException


def generate():
    folder = Path("work/arabic-audio")
    folder.mkdir(exist_ok=True, parents=True)
    for name in ("market", "garden", "sample"):
        words = json.loads((SAMPLES / f"{name}.json").read_text())["src"]["words"]
        for i, entry in sample_cards(name)["ar"]["words"].items():
            if not entry or not (sound := entry.get("pronunciation")):
                continue
            target = folder / (clip_key(words[i], sound) + ".mp3")
            if target.exists():
                continue
            print(name, words[i], sound["guidance"], flush=True)
            req = PronounceRequest(
                text=words[i], tgt_lang="ar", arabic_source=sound["source"]
            )
            for delay in (1, 3, 6):
                try:
                    response = pronounce(req)
                    target.write_bytes(response.body)
                    break
                except HTTPException as exc:
                    if exc.status_code != 429:
                        print("Unavailable", words[i], exc.detail, flush=True)
                        break
                    time.sleep(delay)
            else:
                print("Rate limit", words[i])


if __name__ == "__main__":
    generate()
