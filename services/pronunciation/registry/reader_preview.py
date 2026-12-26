"""Single-writer, loopback-only Listen preview. Never update the B.4 run."""

import base64
import io
import json
import os
import sqlite3
import subprocess
import time
import traceback
import wave
from contextlib import closing
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import process_selection as p
import independent_cuts
import saved_clips
from select_audio import HOME, digest, require

ROOT = p.catalog.ROOT / "work/mfa-reader"
VOICES = {
    "en": "enGBf1-m1",
    "de": "deDEf-v6",
    "es": "esESf21-v1",
    "fr": "frFRf-v4",
    "it": "itITf-v5",
}


def prepare():
    p.review.prepare()
    p.init_words(p.review.stores, ROOT)
    ROOT.mkdir(parents=True, exist_ok=True)
    p.provider = p.mfa_provider.Provider(ROOT, p.review.stores)
    p.db = sqlite3.connect(ROOT / "clips.db")
    p.db.execute("create table if not exists clip(id text primary key,body text)")
    p.recipe = p.catalog.key(
        p.review.batch,
        *[
            digest(Path(module.__file__).read_bytes())
            for module in (p, p.build, p.level, p.mfa_provider)
        ],
    )
    p.texts = {}
    for c, j, h, text, voice, attempt in p.query(f"""
        select json_build_array(campaign,s.source_job,encode(s.master_sha,'hex'),requested_text,voice,attempt)
        from audio_source s join audio_take using(lookup_sha,master_sha)
        where kind!='word' and encode(edition_sha,'hex')='{p.RUN}'"""):
        ref = (c, j, h)
        p.texts[ref] = text
        p.voices[ref] = voice
        if attempt >= 2:
            p.retries.add(ref)


def surface(row, a, b):
    offsets = row["offsets"]
    return row["raw"][offsets[a - row["base"]] : offsets[b - row["base"]]].strip()


def align_page(rows, requested, voice):
    # One MFA startup per page, only on a miss. Import completed matches by
    # model, master, voice and transcript without taking the batch writer lock.
    refs = {
        ref
        for r in rows
        for item in [*r["sentences"], r["paragraph"]]
        if (ref := p.candidate(item))
    }
    refs.update(requested)
    require(all(p.voices[ref] == voice for ref in refs), "voice drift")
    pending = {
        ref: (ref, voice, p.texts[ref])
        for ref in refs
        if not p.provider.get(ref[2], voice, p.texts[ref])
    }
    if requested.isdisjoint(pending):
        return
    offline = HOME / "mfa-only/mfa345.db"
    if offline.exists():
        try:
            with (
                closing(
                    sqlite3.connect(
                        offline.as_uri() + "?mode=ro", uri=True, timeout=0.1
                    )
                ) as db,
                p.provider.db,
            ):
                for ref in list(pending):
                    key = p.provider.key(ref[2], voice, p.texts[ref])
                    hit = db.execute(
                        "select marks,source from alignment where id=?", (key,)
                    ).fetchone()
                    if hit and json.loads(hit[0]):
                        p.provider.db.execute(
                            "insert or ignore into alignment values(?,?,?)", (key, *hit)
                        )
        except sqlite3.OperationalError:
            pass  # A busy or absent staging database is fine for live alignment.
        pending = {
            ref: job
            for ref, job in pending.items()
            if not p.provider.get(ref[2], voice, p.texts[ref])
        }
    if requested.isdisjoint(pending):
        return
    os.environ["B4_DEADLINE"] = str(time.time() + 75)
    hashes, results = p.mfa_provider.remote(
        list(pending.values()),
        p.review.stores,
        p.mfa_provider.MODELS[voice[:4]],
        "local",
    )
    with p.provider.db:
        for ref, v, text in pending.values():
            p.provider.save(
                ref[2],
                v,
                text,
                results.get(ref[2], []),
                json.dumps(hashes, sort_keys=True),
            )


def sentence_ref(item):
    return tuple(item.get("take") or item.get("parent") or ()) or None


def audition(row, item, reason):
    """Private preview only. Split the raw master before remapping word times."""
    ref = sentence_ref(item)
    campaign, job, h = ref
    text = p.texts[ref]
    span = p.locate(text, item["text"])
    require(span, "no unique sentence in master")
    i, j = span
    record = p.provider.get(h, row["voice"], text)
    marks = record and record[0]
    path = p.review.stores[campaign] / h[:2] / h[2:4] / (h + ".flac")
    require(digest(path.read_bytes()) == h, "master drift")
    x, rate = p.sf.read(path)
    require(rate == p.RATE, "sample rate")
    if marks:
        # Both adjacent clicks use the same midpoint, even without a clear pause.
        def edge(k):
            if k == 0:
                return 0
            if k == len(marks):
                return len(x)
            return round((marks[k - 1][1] + marks[k][0]) * rate / 2)

        left, right = edge(i), edge(j)
        x = x[left:right]
        starts = [0] + [m[0] - left / rate for m in marks[i + 1 : j]]
    else:
        require(i == 0 and j == len(p.align.pattern.findall(text)), "no MFA cut")
        starts = [0]
    y, mapped = p.process(x, starts)
    points, groups = p.cue_groups([round(t * rate) for t in mapped], len(y))
    clip = p.build.encode(ROOT, y, points)
    a, b = item["tokens"]
    words = [w for w in row["words"] if a <= w["tokens"][0] < w["tokens"][1] <= b]
    if marks and [w.get("text") for w in words] == p.align.pattern.findall(
        item["text"]
    ):
        tokens = [[words[u]["tokens"][0], words[v - 1]["tokens"][1]] for u, v in groups]
    else:
        tokens = [[a, b]]
        clip["starts"] = [0]
    print("Preview override", job, row["voice"], a, b, reason)
    return {
        **clip,
        "tokens": tokens,
        "timeline": "preview-mfa" if marks else "preview-whole",
    }


@lru_cache(maxsize=2048)
def standalone(voice, text):
    # Mirror the original word selector, including the active exclusion list.
    # Encode both strings as hex because query() takes SQL without parameters.
    matches = list(
        p.query(f"""
        select json_build_array(s.campaign,s.source_job,encode(s.master_sha,'hex'))
        from audio_source s join audio_take t using(lookup_sha,master_sha)
        join audio_revision_head h on h.edition_sha=s.edition_sha
        where s.edition_sha=decode('{p.RUN}','hex') and s.campaign='original'
          and t.kind='word' and s.attempt<2
          and t.voice=convert_from(decode('{voice.encode().hex()}','hex'),'UTF8')
          and s.requested_text=convert_from(decode('{text.encode().hex()}','hex'),'UTF8')
          and not exists (select 1 from audio_remedy r where r.revision=h.revision
              and r.action='excluded' and r.voice=t.voice and r.original=s.requested_text)
    """)
    )
    require(len(matches) == 1, "no unique standalone recording")
    return matches[0]


def original_span(idx, rows, row, lo, hi):
    """Play complete original recordings in order, even across sentence breaks."""
    cursor = lo
    parts = []
    for a, b, *source in p.review.sources(idx)[0]:
        if b <= lo or a >= hi:
            continue
        ref = tuple(source)
        if not (
            cursor == a < b <= hi and ref in p.texts and p.voices[ref] == row["voice"]
        ):
            return None
        text = p.texts[ref]
        if p.align.pattern.findall(text) != p.align.pattern.findall(surface(row, a, b)):
            return None
        parts.append(
            {
                "tokens": [a, b],
                "take": source,
                "text": text,
                "state": "process",
                "timeline": p.MFA,
            }
        )
        cursor = b
    if cursor != hi:
        return None
    align_page(rows, {sentence_ref(item) for item in parts}, row["voice"])
    clips = []
    for item in parts:
        record = p.provider.get(item["take"][2], row["voice"], item["text"])
        if record and record[0]:
            item["alignment_key"] = p.catalog.key(*record)
            try:
                clips.append(p.clip_for(row, item, False))
                continue
            except ValueError:
                pass  # A complete recording can still play with a single cue.
        clips.append(audition(row, item, "original source"))
    print(
        "Preview source span",
        row["location"],
        row["voice"],
        [x["take"][1] for x in parts],
    )
    return clips


SPANISH_REPAIR = p.catalog.ROOT / "work/split-reconciliation/integration/repair189"


def corrected_spanish(row, req, idx, rows):
    """Use only whole replacement clips tied to this exact frozen paragraph."""
    if (
        row["location"] != ["lazarillo", 35, "es", 3]
        or not (SPANISH_REPAIR / "staged.jsonl").is_file()
    ):
        return None
    a, b = req["tokens"]
    paragraph = req["scope"] == "paragraph" and [a, b] == [209, 384]
    if not paragraph and (a != 311 or b not in (312, 369)):
        return None
    scope = req["scope"]
    if scope == "definition":
        require(req["ids"] == [311], "definition span")
    require(
        paragraph or scope in (("definition", "word") if b == 312 else ("sentence",)),
        "scope",
    )
    require(
        row["source_sha"]
        == "7f2e4f8aec12028654de11f7bc75ced48ad2469accf6e3ee90212ba22532f6f4",
        "source drift",
    )
    offset = row["offsets"][311 - row["base"]]
    raw = row["raw"]
    require(raw[offset : offset + 5] == "êbase", "word drift")
    fixed = dict(row, raw=raw[:offset] + "Íbase" + raw[offset + 5 :])
    require(surface(fixed, a, b) == req["text"], "corrected text drift")
    if paragraph:
        # The old final master starts with the last words of the repaired
        # sentence. Reuse only the following sentence to avoid repeating them.
        prefix = original_span(idx, rows, row, a, 311)
        require(prefix, "missing paragraph opening")
        for lo, hi in [(311, 369), (369, b)]:
            _, clips = select(
                dict(
                    req, scope="sentence", tokens=[lo, hi], text=surface(fixed, lo, hi)
                ),
                row["voice"],
            )
            prefix.extend(clips)
        return fixed, prefix
    with (SPANISH_REPAIR / "staged.jsonl").open() as f:
        (record,) = [
            x
            for x in map(json.loads, f)
            if x["voice"] == row["voice"] and x["tokens"] == [a, b]
        ]
    clip = record["clip"]
    require(
        record["location"] == row["location"]
        and record["text"] == req["text"]
        and record["take"][2] == clip["master"]
        and not clip["bounds"],
        "repair mismatch",
    )
    return fixed, [dict(clip, spanish_repair=True)]


def select(req, voice=None):
    lang = req["lang"]
    idx = p.review.pages.index([req["book"], lang, voice or VOICES[lang], req["page"]])
    rows, _ = p.review.page_data(idx)
    a, b = req["tokens"]
    require(type(a) is type(b) is int and 0 <= a < b, "invalid span")

    def saved(index):
        clips = saved_clips.find(
            p.review.batch, row["location"], row["voice"], position, index
        )
        if clips:
            print("Saved clip", row["location"], row["voice"], a, b)
        return clips

    for position, row in enumerate(rows):
        lo, hi = row["paragraph"]["tokens"]
        if not lo <= a < b <= hi:
            continue
        corrected = corrected_spanish(row, req, idx, rows)
        if corrected:
            return corrected
        scope = req["scope"]
        if scope == "definition":
            ids = req["ids"]
            require(
                isinstance(ids, list)
                and ids
                and all(type(i) is int and a <= i < b for i in ids)
                and ids == sorted(set(ids)),
                "invalid card selection",
            )
            # A bilingual unit may be discontinuous. Omit intervening words.
            matches = [
                w
                for w in row["words"]
                if any(w["tokens"][0] <= i < w["tokens"][1] for i in ids)
            ]
            require(
                matches and all(w["state"] == "process" for w in matches), "word held"
            )
            from mfa_words import key

            # A card can select just était inside the recorded word n’était.
            # Use the exact same-voice take and keep the card's own page indices.
            if (
                len(matches) == 1
                and matches[0]["tokens"] != [a, b]
                and ids == list(range(a, b))
            ):
                lo_word, hi_word = matches[0]["tokens"]
                if (
                    lo_word <= a
                    and b <= hi_word
                    and matches[0].get("policy") == "exact"
                ):
                    text = surface(row, a, b)
                    require(text == req["text"], "card text drift")
                    item = {
                        "tokens": [a, b],
                        "text": text,
                        "state": "process",
                        "take": standalone(row["voice"], text),
                    }
                    return row, [p.clip_for(row, item, True)]
            require(
                "".join(key(surface(row, *w["tokens"])) for w in matches)
                == key(req["text"]),
                "card text drift",
            )
            return row, [p.clip_for(row, w, True) for w in matches]
        require(surface(row, a, b) == req["text"], "reader text drift")
        if scope == "word":
            # Display clusters may include leading or trailing punctuation.
            matches = [
                w for w in row["words"] if a <= w["tokens"][0] < w["tokens"][1] <= b
            ]
            require(len(matches) == 1, "word held")
            if clips := saved(row["words"].index(matches[0])):
                return row, clips
            require(matches[0]["state"] == "process", "word held")
            return row, [p.clip_for(row, matches[0], True)]
        entries = row["sentences"] + [row["paragraph"]]
        # A saved clip for exactly this sentence or paragraph wins.
        whole = [len(row["sentences"])] if scope == "paragraph" and [a, b] == [lo, hi] else [
            i for i, x in enumerate(row["sentences"]) if scope == "sentence" and x["tokens"] == [a, b]
        ]
        if whole and (clips := saved(len(row["words"]) + whole[0])):
            return row, clips
        if scope == "paragraph" and [a, b] == [lo, hi]:
            item = row["paragraph"]
            if item["state"] == "process" and "sequence" in item:
                indices = item["sequence"]
            elif p.candidate(item):
                indices = [len(entries) - 1]
            else:
                clips = original_span(idx, rows, row, a, b)
                if clips:
                    return row, clips
                # Replacement sentences can cover a paragraph without an intact source chain.
                indices = list(range(len(row["sentences"])))
                cursor = lo
                for sentence in row["sentences"]:
                    start, end = sentence["tokens"]
                    require(cursor == start < end <= hi, "paragraph gap")
                    cursor = end
                require(cursor == hi, "incomplete paragraph")
        else:
            require(scope == "sentence", "invalid scope")
            indices = [
                i for i, x in enumerate(row["sentences"]) if x["tokens"] == [a, b]
            ]
            if indices and entries[indices[0]]["state"] == "needs_whole_take":
                clips = original_span(idx, rows, row, a, b)
                if clips:
                    return row, clips
        refs = {
            sentence_ref(entries[i])
            if i < len(row["sentences"])
            else p.candidate(entries[i])
            for i in indices
        }
        require(refs and None not in refs, "selection held")
        align_page(rows, refs, row["voice"])
        # Prefer independently checked clips before the private audition fallback.
        failures = {}
        aligned = independent_cuts.aligned_items(row, failures)
        for i in indices:
            if i not in aligned and i < len(row["sentences"]):
                aligned[i] = audition(
                    row, entries[i], failures.get(i, entries[i]["state"])
                )
            require(i in aligned, failures.get(i, "missing clip"))
        return row, [aligned[i] for i in indices]
    raise ValueError("no paragraph")


def response(req):
    with p.db:
        voice = req.get("voice")
        require(voice is None or (isinstance(voice, str) and voice), "invalid voice")
        row, clips = select(req, voice)
    pcm = bytearray()
    timings = []
    for clip in clips:
        h = clip["sha"]
        root = SPANISH_REPAIR if clip.get("spanish_repair") else Path(clip.get("root", ROOT))
        path = root / "media" / h[:2] / (h + ".m4a")
        require(digest(path.read_bytes()) == h, "clip drift")
        data = subprocess.check_output(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(path),
                "-ac",
                "1",
                "-ar",
                str(p.RATE),
                "-f",
                "s16le",
                "pipe:1",
            ],
            timeout=10,
        )
        # Drop AAC padding at every join and offset cues by actual delivered samples.
        data = data[: clip["samples"] * 2]
        offset = len(pcm) // 2
        starts = clip["starts"]
        for (a, b), start, end in zip(
            clip["tokens"], starts, starts[1:] + [len(data) // 2], strict=True
        ):
            require(
                req["tokens"][0] <= a < b <= req["tokens"][1] and start < end,
                "invalid cue",
            )
            timings.append(
                {
                    "word": surface(row, a, b),
                    "start": (offset + start) / p.RATE,
                    "end": (offset + end) / p.RATE,
                    "tokens": [a - req["tokens"][0], b - req["tokens"][0]],
                }
            )
        pcm.extend(data)
    require(timings, "empty clip")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, p.RATE, 0, "NONE", ""))
        wav.writeframes(pcm)
    return {
        "audioContent": base64.b64encode(buf.getvalue()).decode(),
        "wordTimings": timings,
        "voice": row["voice"],
        "timeline": clips[0]["timeline"],
    }


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if (
            self.path != "/pronounce"
            or self.headers.get("Host") != "127.0.0.1:8796"
            or self.headers.get("X-Babeling-Preview") != "reader"
            or "Origin" in self.headers
        ):
            return self.send_error(403)
        try:
            size = int(self.headers["Content-Length"])
            require(0 < size <= 100000, "invalid size")
            result = response(json.loads(self.rfile.read(size)))
            body = json.dumps(result).encode()
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            print("Unavailable:", exc)
            return self.send_error(422)
        except (OSError, RuntimeError, sqlite3.Error, subprocess.SubprocessError):
            traceback.print_exc()
            return self.send_error(503)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    with HTTPServer(("127.0.0.1", 8796), Handler) as server:
        prepare()
        print("Reader preview ready")
        server.serve_forever()
