"""Build an immutable, offline PC staging plan. No launch, upload or publication."""

import hashlib
import json

from ja_catalog import asset, digest, folder, inventory, read, refs, version
from japanese import kana


def batches(rows, voices):
    for v in voices:
        for kind in ["word", "passage"]:
            prompts = {}
            for x in rows:
                if x["holds"]:
                    raise ValueError("unresolved " + x["key"])
                if kind == "word":
                    for a, b, w, r in x.get("audio_words", x["words"]):
                        prompts[asset(v, w, r)] = kana(r, True)
                else:
                    for part in x.get("parts", [x]):
                        prompts[
                            digest([version, v["sha256"], part["ja"], part["katakana"]])
                        ] = part["katakana"]
            items = sorted(prompts, key=lambda k: (len(prompts[k]), k))
            for i in range(0, len(items), 12):
                yield {
                    "voice": v["id"],
                    "temperature": 0.55,
                    "seed": 4271 + i,
                    "texts": {
                        f"{k}-{kind}-guided": prompts[k] for k in items[i : i + 12]
                    },
                }


def export():
    manifest = read(folder / "manifest.json")
    rows, missing, held = inventory()
    if missing or held or manifest["missing"] or manifest["held"] or manifest["review"]:
        raise ValueError("Complete translations and resolve all review holds first")
    voices = refs()
    if manifest["version"] != version or manifest["voices"] != voices:
        raise ValueError("roster drift")
    draft = (folder / "draft.jsonl").read_bytes()
    if hashlib.sha256(draft).hexdigest() != manifest["sha256"]:
        raise ValueError("changed draft")
    prepared = list(map(json.loads, draft.splitlines()))
    for x, y in zip(rows, prepared, strict=True):
        if "audio_words" not in y:
            raise ValueError("Replan with inflected playback units")
        if any(x[k] != y[k] for k in x):
            raise ValueError("edition drift")
    approval = read(folder / "release-review.json", {})
    if approval.get("approved_manifest") != digest(manifest) or not all(
        approval.get(k) is True
        for k in ["reference", "readings", "native_listening", "pane_bindings"]
    ):
        raise ValueError(
            "Review reference, native listening, readings and pane bindings for "
            + digest(manifest)
        )
    dest = folder / manifest["sha256"]
    dest.mkdir(exist_ok=True)
    plan = {
        "version": version,
        "voices": voices,
        "batches": list(batches(prepared, voices)),
    }
    with (dest / "full.json").open("x") as f:
        json.dump(plan, f, ensure_ascii=False)
    print(dest, len(plan["batches"]), "batches")


if __name__ == "__main__":
    export()
