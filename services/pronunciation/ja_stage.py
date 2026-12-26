"""Offline Audio First Japanese staging. Run from repository root."""

import hashlib
import json
import random
import re
import zipfile
from pathlib import Path

from japanese import RISK, check_reading, kana, tokenizer

out = Path("outputs/ja-stage")
version = "ja-stage-1"


def digest(x):
    return hashlib.sha256(
        json.dumps(x, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()


def refs():
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile("outputs/ja-narrators/japanese-E-B.zip") as z:
        voices = json.loads(z.read("manifest.json"))["voices"]
        if [v["id"] for v in voices] != ["jaJP-fE-47e6b988", "jaJP-mB-678cac52"]:
            raise ValueError("roster")
        for v in voices:
            b = z.read(v["ref_audio"])
            if (
                hashlib.sha256(b).hexdigest() != v["sha256"]
                or z.read(v["ref_audio"][:-3] + "txt").decode().strip() != v["ref_text"]
            ):
                raise ValueError("reference")
            if (
                json.loads(Path("outputs/narrator-check/voices.json").read_text())[
                    v["id"]
                ]["ref_text"]
                != v["ref_text"]
            ):
                raise ValueError("trial")
            (out / (v["id"] + ".wav")).write_bytes(b)
        return voices


def corpus():
    books = json.loads(Path("outputs/audio-first/published.json").read_text())
    stats = {"planned": 0, "available": 0, "slots": 0, "chars": 0}

    def index(r):
        pairs = [
            ((p["par_id"], s["sent_id"]), s)
            for p in r["paragraphs"]
            for s in p["sentences"]
        ]
        if len(dict(pairs)) != len(pairs):
            raise ValueError("duplicate ID")
        return dict(pairs)

    with open("work/catalog-eight/full/plan.jsonl") as plan:
        for line in plan:
            r = json.loads(line)
            book, page = r["book"], r["page"]
            if book not in books:
                continue
            stats["planned"] += 1
            src = index(r)
            stats["slots"] += len(src)
            p = (
                Path("work/catalog-eight/editions")
                / book
                / "pages"
                / f"{page:05}"
                / "ja.json"
            )
            if not p.exists():
                continue
            dst = index(json.loads(p.read_text()))
            if list(src) != list(dst):
                continue
            stats["available"] += 1
            for (par, sid), s in src.items():
                t = dst[par, sid]["target"]
                stats["chars"] += len(t)
                yield {
                    "book": book,
                    "page": page,
                    "par": par,
                    "sent": sid,
                    "ja": t,
                    "source": s["source"],
                }
    print(stats, flush=True)


def phonetic(t):
    import pyopenjtalk

    return re.sub("[^ぁ-ゖー]", "", kana(pyopenjtalk.g2p(t, kana=True)))


number = re.compile(
    r"[0-9０-９一二三四五六七八九十百千万億]+(?:[.．][0-9０-９]+)?(?:キロメートル|メートル|キロ|時半|時間|日間|日目|人|本|枚|匹|歳|円|年|月|日|時|分|秒|回|つ|％|%|km|kg|cm)"
)


def resolve(row, glossary=None, overrides=None):
    t = row["ja"]
    ms = list(tokenizer().tokenize(t))
    ends = {m.end() for m in ms}
    edits = []
    words = []
    holds = []
    stop = 0
    for m in ms:
        a, b = m.begin(), m.end()
        if a < stop:
            continue
        w = t[a:b]
        r = kana(m.reading_form())
        reason = ""
        pos = m.part_of_speech()
        n = number.match(t, a)
        name = next(
            (
                x
                for x in sorted(glossary or {}, key=len, reverse=True)
                if t.startswith(x, a) and a + len(x) in ends
            ),
            None,
        )
        if a in (overrides or {}):
            w, r = overrides[a]
            b = a + len(w)
            if not w or b not in ends or t[a:b] != w:
                raise ValueError("shifted override")
            reason = "reviewed"
        elif name:
            w = name
            b = a + len(w)
            r = glossary[w]
            reason = "book"
        elif n and n.end() in ends:
            w = n.group()
            b = n.end()
            reason = "number"
            if w == "十分":
                if t.count(w) > 1:
                    holds.append([a, w])
                    reason = ""
                elif re.search(
                    r"\b(?:ten|10) minutes?\b", row["source"], re.IGNORECASE
                ):
                    r = "じゅっぷん"
                elif (
                    re.search(r"\b(enough|sufficient)\b", row["source"], re.IGNORECASE)
                    or t[b:].startswith(("な", "だ", "です", "でした", "すぎる"))
                    and not t[:a].endswith("時")
                ):
                    r = "じゅうぶん"
                else:
                    holds.append([a, w])
                    r = phonetic(w)
                    reason = ""
            else:
                r = phonetic(
                    w.replace("km", "キロメートル")
                    .replace("kg", "キログラム")
                    .replace("cm", "センチメートル")
                )
                if w in ("一日", "1日", "１日"):
                    if t[:a].endswith("月"):
                        r = "ついたち"
                    else:
                        holds.append([a, w])
                        reason = ""
        elif (
            w == "空"
            and t.count(w) == 1
            and re.search(r"\b(empty|sky)\b", row["source"], re.IGNORECASE)
        ):
            r = "から" if "empty" in row["source"].lower() else "そら"
            reason = "context"
        elif re.fullmatch("[ァ-ヶー]+", w):
            r = kana(w)
        elif w == "何" and t[b:].startswith(("を", "が", "か", "も")):
            r = "なに"
            reason = "particle context"
        elif (
            w
            in (
                "行っ",
                "開け",
                "生",
                "上手",
                "人気",
                "今日",
                "明日",
                "昨日",
                "一昨日",
                "後",
                "最中",
                "市場",
                "下手",
            )
            or RISK.fullmatch(w)
            or pos[1] == "固有名詞"
            or m.is_oov()
            and w.isalnum()
        ):
            holds.append([a, w])
        elif pos[0] == "助詞":
            r = {"は": "わ", "へ": "え", "を": "お"}.get(w, r)
        if any(a < idx < b for idx in overrides or {}):
            raise ValueError("overlapping override")
        stop = b
        if not re.fullmatch("[ぁ-ゖー]+", r):
            if reason:
                raise ValueError(w)
            if w.isalnum():
                holds.append([a, w])
            continue
        check_reading(r)
        if reason and reason != "particle context":
            edits.append((a, b, r))
        words.append([a, b, w, r])
    if set(overrides or {}) - {a for a, b, r in edits}:
        raise ValueError("unused override")

    def apply(k):
        s = t
        for a, b, r in reversed(edits):
            s = s[:a] + kana(r, k) + s[b:]
        return s

    return dict(
        row,
        words=words,
        katakana=apply(True),
        hiragana=apply(False),
        full=phonetic(apply(True)),
        holds=holds,
    )


def sample():
    rng = random.Random(8128)
    rows = list(corpus())
    rng.shuffle(rows)
    old = Path("outputs/ja-b")
    cases = [
        dict({**x, **y}, word=x["word"], reading=y["word"], split="challenge")
        for x, y in zip(
            json.loads(Path(old / "items.json").read_text()),
            json.loads(Path(old / "readings.json").read_text()),
            strict=True,
        )
    ]
    seen = {x["ja"] for x in cases}
    for split, count in [("random", 44), ("counter", 4), ("long", 4)]:
        for row in rows:
            t = row["ja"]
            if t in seen or not (4 <= len(t) <= (135 if split == "long" else 70)):
                continue
            if (
                split == "long"
                and len(t) < 85
                or split == "counter"
                and not number.search(t)
            ):
                continue
            x = resolve(row)
            opts = [
                w
                for w in x["words"]
                if re.search("[一-龯ァ-ヶ]", w[2])
                and len(w[3]) >= 2
                and (split != "counter" or number.fullmatch(w[2]))
            ]
            if not opts or not x["full"]:
                continue
            a, _b, w, r = rng.choice(opts)
            cases.append(dict(x, word=w, reading=r, start=a, split=split))
            seen.add(t)
            count -= 1
            if not count:
                break
        if count:
            raise ValueError(split)
    return cases


if __name__ == "__main__":
    out.mkdir(exist_ok=True, parents=True)
    voices = refs()
    if not (out / "cases.json").exists():
        cases = sample()
        (out / "cases.json").write_text(json.dumps(cases, ensure_ascii=False, indent=1))
