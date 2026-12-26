"""Resumable local rehearsal using the pilot MLX environment."""

import json
import sys
import time
from pathlib import Path

import mlx.core as mx
import numpy as np
import soundfile as sf
from ja_stage import kana, out, refs, version
from mlx_audio.tts.utils import load_model


def plan(cases, voices, retries=None):
    for kind in ("word", "passage"):
        line = kind == "passage"
        indices = sorted(
            range(len(cases)),
            key=lambda i: len(cases[i]["full" if line else "reading"]),
        )
        for start in range(0, len(indices), 12):
            ids = indices[start : start + 12]
            for v in voices:
                for mode in ["retry"] if retries is not None else ["raw", "guided"]:
                    prompts = {}
                    for i in ids:
                        x = cases[i]
                        key = f"{v['id']}-{i}-{kind}"
                        if mode == "retry" and key not in retries:
                            continue
                        t = (
                            x["ja" if line else "word"]
                            if mode == "raw"
                            else x["katakana"]
                            if line
                            else kana(x["reading"], True)
                        )
                        if mode == "retry":
                            t = x["hiragana"] if line else t + "。"
                        prompts[key + "-" + mode] = t
                    if prompts:
                        yield {
                            "voice": v["id"],
                            "texts": prompts,
                            "seed": 4271 + start + (mode == "retry") * 1000,
                            "temperature": 0.55,
                            "max_tokens": 48
                            if not line
                            else max(100, max(len(t) for t in prompts.values()) * 5),
                        }
    for v in voices:
        if retries is None:
            for i in range(0, 24, 12):
                yield {
                    "voice": v["id"],
                    "texts": {
                        f"{v['id']}-{j}-passage-full": kana(cases[j]["full"], True)
                        + "。"
                        for j in range(i, i + 12)
                    },
                    "seed": 4271 + i,
                    "temperature": 0.55,
                    "max_tokens": 160,
                }


def run():
    voices = refs()
    retry = "retry" in sys.argv
    batches = list(
        plan(
            json.loads(Path(out / "cases.json").read_text()),
            voices,
            json.loads(Path(out / "retry.json").read_text()) if retry else None,
        )
    )
    name = out / ("fallback.json" if retry else "plan.json")
    manifest = {"version": version, "batches": batches, "voices": voices}
    if name.exists() and json.load(name.open()) != manifest:
        raise ValueError("changed run")
    name.write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    if "--plan-only" in sys.argv:
        return
    (out / "audio").mkdir(exist_ok=True)
    model = load_model(str(Path("outputs/ja-pilot/model").resolve()))
    for b in batches:
        paths = [out / "audio" / (k + ".wav") for k in b["texts"]]
        if all(p.exists() for p in paths):
            continue
        mx.random.seed(b["seed"])
        start = time.monotonic()
        v = next(v for v in voices if v["id"] == b["voice"])
        for a in model.batch_generate(
            texts=list(b["texts"].values()),
            ref_audio=str(out / (v["id"] + ".wav")),
            ref_text=v["ref_text"],
            lang_code="japanese",
            max_tokens=b["max_tokens"],
            temperature=b["temperature"],
        ):
            p = paths[a.sequence_idx]
            if p.exists():
                continue
            x = np.array(a.audio).reshape(-1)
            assert len(x) and np.isfinite(x).all() and a.sample_rate == 24000
            tmp = p.with_suffix(".tmp.wav")
            sf.write(tmp, x, 24000)
            tmp.replace(p)
        assert all(p.exists() for p in paths)
        print(paths[0].stem, len(paths), round(time.monotonic() - start, 2), flush=True)
        mx.clear_cache()


if __name__ == "__main__":
    run()
