"""Offline triage only. The audit transcript must never drive retry selection."""

import hashlib
import json
import re
import sys

from ja_stage import out
from rapidfuzz.distance import Levenshtein

if "--cuda" in sys.argv:
    out = out.with_name("ja-cuda")
from fleet import checked


def norm(t):
    t = (
        re.sub("[^ぁ-ゖー]", "", t)
        .replace("を", "お")
        .replace("づ", "ず")
        .replace("ぢ", "じ")
    )
    for group, v in [
        ("あかがさざただなはばぱまやらわゃ", "あ"),
        ("いきぎしじちにひびぴみり", "い"),
        ("うくぐすずつぬふぶぷむゆるゅ", "う"),
        ("えけげせぜてでねへべぺめれ", "え"),
        ("おこごそぞとどのほぼぽもよろょ", "お"),
    ]:
        t = re.sub("([" + group + "])ー", r"\g<1>" + v, t)
    return re.sub("([おこごそぞとどのほぼぽもよろょ])う", r"\g<1>お", t)


def variants(t):
    out = {norm(t)}
    for a, b in [
        ("じゅっぷん", "じっぷん"),
        ("とうとき", "たっとき"),
        ("ぶっだ", "ぶつだ"),
        ("わたし", "わたくし"),
        ("しちじ", "ななじ"),
        ("なにも", "なんも"),
    ]:
        out.update([s.replace(a, b) for s in out if a in s])
    return out


def error(target, heard, line):
    # Transcribers may restore orthographic particles at acoustic /wa/ and /e/.
    a = variants(target)
    if line:
        for b, c in [("わ", "は"), ("は", "わ")]:
            a.update([s.replace(b, c) for s in a])
    return min(Levenshtein.distance(s, norm(heard)) for s in a)


def hit(target, heard, line):
    return any(
        (t in norm(heard) if line else t == norm(heard)) for t in variants(target)
    )


def reasons(take, line):
    if take["qc"]:
        return [take["qc"]]
    why = []
    if line:
        if take["screenRate"] > 0.23:
            why.append("large kana difference")
        if not take["ending"]:
            why.append("ending differs")
        if take["rate"] > 11 or take["rate"] < 2:
            why.append("unusual pace")
        if not take["screenHit"]:
            why.append("focus missing")
    else:
        if not take["screenHit"]:
            why.append("word differs")
        if take["seconds"] < 0.32:
            why.append("very short")
    return why


def retry(take, line):
    return bool(
        take["qc"]
        or (
            take["screenRate"] >= 0.30 and (not take["screenHit"] or not take["ending"])
        )
        or (not line and not take["screenHit"] and take["seconds"] < 0.32)
    )


def recommend(a, b, line):
    # Never discard the initial clip. A better-looking candidate still requires review.
    if (
        b
        and not reasons(b, line)
        and (
            a["qc"]
            or (
                b["screenRate"] + 0.12 < a["screenRate"]
                and 0.66 < b["seconds"] / a["seconds"] < 1.5
            )
        )
    ):
        return "compare retry"
    return "hold original" if reasons(a, line) else "keep original"


def data(name):
    p = out / (name + ".json")
    return json.loads(p.read_text()) if p.exists() else {}


def evaluate():
    cases = data("cases")
    plan = data("plan")
    prompts = {
        k: t
        for b in plan["batches"]
        + data("fallback").get("batches", [])
        + data("temp").get("batches", [])
        for k, t in b["texts"].items()
    }
    flags = set()
    for log in ("render.log", "retry.log", "temp.log"):
        if not (out / log).exists():
            continue
        for line in (out / log).read_text().splitlines():
            if not line.startswith('{"name"'):
                continue
            event = json.loads(line)
            if event.get("event") == "batch":
                flags.update(
                    k
                    for (_, k), bad in zip(event["keys"], event["bad"], strict=True)
                    if bad
                )
    screen = data("asr")
    audit = data("second")
    quality = data("quality")
    whisper = data("whisper")
    rows = []
    todo = []
    for j, v in enumerate(plan["voices"]):
        for i, x in enumerate(cases):
            for kind in ("word", "passage"):
                key = f"{v['id']}-{i}-{kind}"
                line = kind == "passage"
                expected = x["full" if line else "reading"]
                target = x["reading"]
                takes = {}
                for mode in ["raw", "guided", "full", "retry", "temp"]:
                    k = key + "-" + mode
                    if k not in screen or k not in audit:
                        continue
                    p = out / "audio" / (k + ".wav")
                    raw = p.read_bytes()
                    if (
                        hashlib.sha256(raw).hexdigest() != screen[k]["sha"]
                        or screen[k]["sha"] != audit[k]["sha"]
                    ):
                        raise ValueError(k)
                    qc, _, sec = checked(raw, kind, prompts[k])
                    if k in flags:
                        qc = qc or "worker flag"
                    s = screen[k]["heard"]
                    a = audit[k]["heard"]
                    n = len(norm(expected))
                    q = quality.get(k, {})
                    takes[mode] = {
                        "file": str(p.relative_to(out)),
                        "prompt": prompts[k],
                        "seconds": round(sec, 3),
                        "qc": qc,
                        "rate": round(n / sec, 2),
                        "screen": s,
                        "audit": a,
                        "whisper": whisper.get(k),
                        "screenRate": error(expected, s, line) / n,
                        "edits": error(expected, a, line),
                        "size": n,
                        "screenHit": hit(target, s, line),
                        "hit": hit(target, a, line),
                        "ending": norm(expected)[-3:] == norm(s)[-3:],
                        "mos": q.get("mos"),
                        "sim": q.get("sim", [None, None])[j],
                    }
                if not {"raw", "guided"} <= takes.keys():
                    continue
                a, b = takes["raw"], takes["guided"]
                why = reasons(b, line)
                if retry(b, line):
                    todo.append(key)
                status = recommend(b, takes.get("retry"), line)
                change = (
                    "gain"
                    if b["hit"] and not a["hit"]
                    else "loss"
                    if a["hit"] and not b["hit"]
                    else "same"
                )
                rows.append(
                    {
                        "key": key,
                        "index": i,
                        "voice": v["name"],
                        "kind": kind,
                        "split": x["split"],
                        "expected": expected,
                        "target": target,
                        "takes": takes,
                        "change": change,
                        "status": status,
                        "why": why,
                        "disagree": b["screenHit"] != b["hit"],
                    }
                )
    print(len(rows), "paired, retries", len(todo))
    if "--freeze" in sys.argv:
        if len(rows) != len(cases) * 4:
            raise ValueError("incomplete")
        if (out / "retry.json").exists() and data("retry") != todo:
            raise ValueError("retry drift")
        (out / "retry.json").write_text(json.dumps(todo))
    (out / "review.json").write_text(json.dumps(rows, ensure_ascii=False))
    (out / "data.js").write_text(
        "const data="
        + json.dumps({"cases": cases, "rows": rows}, ensure_ascii=False)
        + ";"
    )
    return rows


if __name__ == "__main__":
    evaluate()
