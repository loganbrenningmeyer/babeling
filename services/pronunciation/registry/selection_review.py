"""Loopback-only B.3 originals and private B.4 review clips."""

import argparse
import copy
import io
import json
import re
import sqlite3
import subprocess
import threading
import wave
from contextlib import closing
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path

from select_audio import PINS, RUN, SOURCE, catalog, digest, require
from selection_store import HOME, query


def prepare():
    global batch, pages, source, stores
    (batch,) = query(
        "select to_json(batch) from audio_current_selection group by batch"
    )
    pages = list(
        query("""select json_build_array(book,lang,voice,page) from audio_current_selection
        group by book,lang,voice,page order by book,lang,voice,page""")
    )
    data = (catalog.default / SOURCE).read_bytes()
    require(digest(data) == PINS[SOURCE], "Frozen source changed")
    source = {}
    for line in data.splitlines():
        *loc, raw, cs, _, offsets = json.loads(line)
        source[tuple(loc)] = (raw, cs[0][2], offsets)
    stores = {}
    for name in ("original", "sentence-v1"):
        if os.getenv("B4_MASTER_ROOT"):
            stores[name] = Path(os.environ["B4_MASTER_ROOT"]).resolve(strict=True) / name
            require(stores[name].is_dir(), "Missing B.4 store")
            continue
        with closing(
            sqlite3.connect((HOME / (name + ".db")).as_uri() + "?mode=ro", uri=True)
        ) as db:
            stores[name] = Path(
                db.execute("SELECT value FROM meta WHERE key='store'").fetchone()[0]
            )


@lru_cache(16)
def page_data(idx):
    book, lang, voice, page = pages[idx]
    require(
        all(re.fullmatch(r"[\w-]+", x) for x in (book, lang, voice, batch)),
        "Invalid key",
    )
    rows = list(
        query(f"""select mapping from audio_current_selection where batch='{batch}' and book='{book}'
        and lang='{lang}' and voice='{voice}' and page={page} order by par""")
    )
    require(rows, "Restart after a change of batch")
    clips = []
    for r in rows:
        raw, base, offsets = source[tuple(r["location"])]
        require(digest(raw.encode()) == r["source_sha"], "Source drift")
        r.update(raw=raw, base=base, offsets=offsets)
        for item in [*r["words"], *r["sentences"], r["paragraph"]]:
            if item["state"] != "process":
                continue
            parts = (
                [item]
                if "take" in item
                else [r["sentences"][i] for i in item["sequence"]]
            )
            if not all(p["state"] == "process" and "take" in p for p in parts):
                continue
            item["clips"] = []
            for part in parts:
                item["clips"].append(f"/clip/{batch}/{idx}/{len(clips)}")
                clips.append(part["take"])
    return rows, clips


@lru_cache(12)
def audio(campaign, sha):
    require(re.fullmatch("[0-9a-f]{64}", sha), "Invalid master")
    data = (stores[campaign] / sha[:2] / sha[2:4] / (sha + ".flac")).read_bytes()
    require(digest(data) == sha, "Master mismatch")
    return preview_wav(data)


@lru_cache(12)
def processed_audio(sha):
    data = (HOME / "mfa-only" / "media" / sha[:2] / (sha + ".m4a")).read_bytes()
    require(digest(data) == sha, "Media drift")
    return preview_wav(data)


def preview_wav(data):
    """Keep the browser independent of AAC and FLAC codec support."""
    pcm = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            "pipe:0",
            "-ac",
            "1",
            "-ar",
            "24000",
            "-f",
            "s16le",
            "-c:a",
            "pcm_s16le",
            "pipe:1",
        ],
        input=data,
        stdout=subprocess.PIPE,
        check=True,
    ).stdout
    output = io.BytesIO()
    with wave.open(output, "wb") as f:
        f.setparams((1, 2, 24000, 0, "NONE", ""))
        f.writeframes(pcm)
    return output.getvalue()


def interval(header, size):
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", header)
    if not m or not any(m.groups()):
        raise ValueError
    a, b = m.groups()
    start = int(a) if a else max(0, size - int(b))
    end = min(size, int(b) + 1) if a and b else size
    if start >= end:
        raise ValueError
    return start, end


def processed_page(idx):
    rows = copy.deepcopy(page_data(idx)[0])
    path = HOME / "mfa-only" / batch / (catalog.key(*pages[idx]) + ".json")
    manifest = json.loads(path.read_bytes()) if path.exists() else None
    if manifest:
        require(
            manifest["page"] == pages[idx] and len(manifest["rows"]) == len(rows),
            "Manifest drift",
        )
    allowed = set()
    for n, r in enumerate(rows):
        items = [*r["words"], *r["sentences"], r["paragraph"]]
        results = (
            manifest["rows"][n]
            if manifest
            else [{"hold": "not_rendered_yet"}] * len(items)
        )
        for item, result in zip(items, results, strict=True):
            item.pop("clips", None)
            if "hold" in result:
                item["original_state"] = item["state"]
                item["state"] = result["hold"]
                continue
            cues = result["clips"]
            item["cues"] = cues
            item["state"] = (
                "review_cut" if any(c["review"] for c in cues) else "rendered"
            )
            item["clips"] = [f"/media/{batch}/{idx}/{c['sha']}" for c in cues]
            allowed.update(c["sha"] for c in cues)
    return rows, allowed


diagnostic_lock = threading.Lock()

EXPLANATIONS = {
    "mfa_missing_output": "MFA returned no intervals for this recording.",
    "mfa_unmapped": "The MFA labels do not match the transcript.",
    "mfa_unknown_phone_word": "MFA returned an unknown word label.",
    "mfa_invalid_intervals": "MFA returned overlapping or invalid intervals.",
    "shared_group_hold": "Another sentence in the same recording failed the cut checks.",
    "compressed_cue": "Highlight starts are too close together, or the last word ends too soon.",
    "compressed_alignment": "An aligned word at or near this cut lasts less than 40 ms.",
    "neighbor_review": "The neighboring sentence has not cleared the shared boundary check.",
    "cut_disagreement": "Alignment passes disagree about the cut position.",
    "pause_disagreement": "The two passes disagree about where the pause occurs.",
    "short_pause": "Too little quiet audio to pad both sides of this cut.",
    "competing_pauses": "Several pauses could be the sentence break.",
    "no_clear_pause": "No distinct silence at the expected sentence break.",
    "weak_neighbor": "Too little speech detected on one side of the boundary.",
    "uncertain_edge": "Low alignment confidence at a boundary word.",
    "ambiguous_text": "The phrase cannot be uniquely located within its source.",
    "needs_whole_take": "No matching continuous sentence recording. Listen for a change in phrasing at the join.",
    "token_mismatch": "Spoken words do not map exactly to the displayed tokens.",
    "retry_review": "This recording required multiple synthesis attempts.",
    "review_cut": "Check both edges for a clipped word or speech from the next sentence.",
    "paragraph_hold": "This paragraph has an unresolved text or recording check.",
    "blocked": "No complete approved paragraph selection.",
    "sequence_incomplete": "A component sentence failed processing.",
    "missing": "No matching standalone recording.",
    "suppressed": "Intentionally omitted as a standalone pronunciation.",
    "silent": "No spoken text expected.",
    "not_rendered_yet": "Processing has not reached this page.",
}


@lru_cache(24)
def sources(idx):
    book, lang, voice, page = pages[idx]
    # page_data validates all keys before interpolation.
    page_data(idx)
    spans = list(
        query(f"""select json_build_array(p.lo,p.hi,s.campaign,s.source_job,encode(s.master_sha,'hex'))
      from audio_source_span p join audio_source s on s.edition_sha=p.edition_sha and s.source_unit=p.original_unit
      join audio_take t using(lookup_sha,master_sha)
      where p.edition_sha=decode('{RUN}','hex') and p.book='{book}' and p.page={page}
      and p.lang='{lang}' and s.campaign='original' and t.voice='{voice}' order by p.lo""")
    )
    reasons = {
        (par, a, b): reason
        for par, a, b, reason in query(f"""select json_build_array(par,lo,hi,body->>'reason')
      from audio_current_rule where mode='acoustic' and book='{book}' and page={page} and lang='{lang}'
      and body->>'voice'='{voice}'""")
    }
    return spans, reasons


def join_at(t, r, marks):
    words = r["words"]
    left = [w for w in words if w["tokens"][1] <= t]
    right = [w for w in words if w["tokens"][0] >= t]
    start = left[-1]["tokens"][0] if left else max(r["base"], t - 1)
    end = (
        right[0]["tokens"][1]
        if right
        else min(r["base"] + len(r["offsets"]) - 1, t + 1)
    )
    marks.append([start, end])
    a1, m1, b1 = [r["offsets"][v - r["base"]] for v in (start, t, end)]
    return f" “{r['raw'][a1:m1].strip()}” → “{r['raw'][m1:b1].strip()}”."


def audition(idx, processed):
    if processed:
        rows = processed_page(idx)[0]
    else:
        rows = copy.deepcopy(page_data(idx)[0])
    spans, reasons = sources(idx)
    refs = []
    for n, r in enumerate(rows):
        sentences = r["sentences"]
        par = r["location"][3]
        entries = [*r["words"], *sentences, r["paragraph"]]
        for k, x in enumerate(entries):
            state = x["state"]
            if not x.get("cues"):
                x["timing"] = f"/timing/{idx}/{int(processed)}/{n}/{k}"
            if x.get("clips") and state != "review_cut":
                continue
            a, b = x["tokens"]
            matches = [s for s in spans if s[0] < b and a < s[1]]
            reason = reasons.get((par, a, b)) if state == "neighbor_review" else None
            note = EXPLANATIONS.get(
                reason or state, (reason or state).replace("_", " ")
            )

            marks = []
            if x is r["paragraph"]:
                for j, s in enumerate(sentences):
                    if s["state"] not in (
                        "rendered",
                        "silent",
                        "process",
                        "review_cut",
                    ) or (s["state"] == "process" and not s.get("clips")):
                        marks.append(s["tokens"])
                        note += f" Sentence {j + 1} · {s['state'].replace('_', ' ')} · {s['text'][:65]}."
                if r["holds"]:
                    note += " " + ", ".join(r["holds"])
            elif k >= len(r["words"]):
                for lo, hi, *ref in matches:
                    if lo < a:
                        note += " Shared start" + join_at(a, r, marks)
                    if hi > b:
                        note += " Shared end" + join_at(b, r, marks)
                    if a < lo < b:
                        note += " Recording changes at" + join_at(lo, r, marks)
                if x.get("cues"):
                    bounds = x["cues"][0]["bounds"]
                    if bounds:
                        note += f" Cut at {bounds[0] / 24000:.3f}–{bounds[1] / 24000:.3f} s on the processed source."
            x.update(note=note, marks=marks or [[a, b]])
            if x.get("clips"):
                continue
            direct = x.get("take") or x.get("parent")
            takes = [direct] if direct else [s[2:] for s in matches]
            if not takes:
                x["note"] += " No source recording available."
                continue
            x["preview"] = (
                "Original recording"
                if x.get("take") and not x.get("processed_range")
                else "Original context"
            )
            if len(takes) > 1:
                x["preview"] = f"Original sequence · {len(takes)} recordings"
            x["clips"] = []
            for ref in takes:
                x["clips"].append(f"/preview/{batch}/{idx}/{ref[0]}/{ref[2]}")
                refs.append((ref[0], ref[2]))
    return rows, refs


@lru_cache(256)
def raw_timing(idx, processed, n, k):
    r = audition(idx, bool(processed))[0][n]
    entries = [*r["words"], *r["sentences"], r["paragraph"]]
    x = entries[k]
    if not x.get("clips") or x.get("cues"):
        return b"[]"
    if k < len(r["words"]) and x.get("take"):
        return json.dumps([{"tokens": [x["tokens"]], "starts": [0]}]).encode()
    spans = sources(idx)[0]
    parts = []
    for url in x["clips"]:
        if url.startswith("/clip/"):
            ref = page_data(idx)[1][int(url.split("/")[-1])]
        else:
            ref = x.get("take") or x.get("parent")
            if not ref:
                ref = next(s[2:] for s in spans if s[-1] == url.split("/")[-1])
        a, b = x["tokens"]
        bounds = next(
            (s[:2] for s in spans if s[2:] == ref and s[0] < b and a < s[1]), None
        )
        if bounds is None:
            bounds = next(
                (s["tokens"] for s in r["sentences"] if s.get("take") == ref),
                x["tokens"],
            )
        parts.append((ref, bounds))
    return subprocess.check_output(
        [catalog.HERE / "review-cues", "--raw"],
        input=json.dumps([r, parts]).encode(),
        timeout=90,
    )


class Handler(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if self.headers.get("Host") not in (
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        ):
            return self.send_error(403)
        kind = "application/json"
        try:
            if self.path == "/":
                data = Path(__file__).with_name("selection_review.html").read_bytes()
                kind = "text/html; charset=utf-8"
            elif self.path == "/ready":
                known = {p.stem for p in (HOME / "mfa-only" / batch).glob("*.json")}
                data = json.dumps(
                    [i for i, page in enumerate(pages) if catalog.key(*page) in known]
                ).encode()
            elif self.path == "/pages":
                data = json.dumps(pages).encode()
            elif self.path == "/coverage.csv":
                data = (HOME / "selection-coverage.csv").read_bytes()
                kind = "text/csv"
            elif m := re.fullmatch(r"/processed/([0-9]+)", self.path):
                data = json.dumps(audition(int(m[1]), True)[0]).encode()
            elif m := re.fullmatch(
                r"/timing/([0-9]+)/([01])/([0-9]+)/([0-9]+)", self.path
            ):
                with diagnostic_lock:
                    data = raw_timing(*map(int, m.groups()))
            elif m := re.fullmatch(
                f"/preview/{batch}/([0-9]+)/(original|sentence-v1)/([a-f0-9]{{64}})",
                self.path,
            ):
                idx = int(m[1])
                if not any(
                    (m[2], m[3]) in audition(idx, flag)[1] for flag in (True, False)
                ):
                    return self.send_error(404)
                data = audio(m[2], m[3])
                kind = "audio/wav"
            elif m := re.fullmatch(
                f"/media/{batch}/([0-9]+)/([a-f0-9]{{64}})", self.path
            ):
                sha = m[2]
                if sha not in processed_page(int(m[1]))[1]:
                    return self.send_error(404)
                data = processed_audio(sha)
                kind = "audio/wav"
            elif m := re.fullmatch(r"/page/(\d+)", self.path):
                data = json.dumps(audition(int(m[1]), False)[0]).encode()
            elif m := re.fullmatch(f"/clip/{batch}/([0-9]+)/([0-9]+)", self.path):
                campaign, _, sha = page_data(int(m[1]))[1][int(m[2])]
                data = audio(campaign, sha)
                kind = "audio/wav"
            else:
                return self.send_error(404)
        except (
            OSError,
            ValueError,
            IndexError,
            KeyError,
            subprocess.SubprocessError,
        ) as e:
            self.log_error("%s", e)
            return self.send_error(500, "Local selection or master unavailable")
        size = len(data)
        if "Range" in self.headers:
            try:
                a, b = interval(self.headers["Range"], size)
            except ValueError:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {a}-{b - 1}/{size}")
            data = data[a:b]
        else:
            self.send_response(200)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8793)
    args = parser.parse_args()
    prepare()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"http://127.0.0.1:{args.port}/", flush=True)
    server.serve_forever()
