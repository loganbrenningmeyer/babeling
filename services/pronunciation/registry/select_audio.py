"""Build private playback candidates from one read-only registry snapshot."""

import gzip
import json
import subprocess
import tempfile
from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

import catalog  # isort: skip
from repair_first import PINS, RUN, WORD, digest, prompt, require

HOME = catalog.default.parent / "audio-registry/consolidated"
SOURCE = "split-audit/verified.jsonl"


def snapshot():
    # Stream compact arrays in a single transaction. Avoid COPY escaping JSON.
    queries = [
        "revision from audio_revision_head where encode(edition_sha,'hex')='"
        + RUN
        + "'",
        """s.campaign,s.source_job,encode(s.master_sha,'hex'),t.lang,t.voice,t.kind,
        s.requested_text,s.source_unit,s.attempt,s.sentence_provenance->'occurrences'
        from audio_source s join audio_take t using(lookup_sha,master_sha)
        join audio_revision_head h on h.edition_sha=s.edition_sha""",
        "voice,original from audio_remedy join audio_revision_head using(revision) where action='excluded'",
        """book,page,lang,par,pane_sha,build,source_sha,lo,hi,holds
        from audio_paragraph join audio_revision_head using(revision)""",
        """book,page,lang,par,mode,case when mode='word_owner'
        then jsonb_build_array(lo,hi,body->>'text') else body end from audio_current_rule
        where mode not in ('word','passage')""",
        """book,page,lang,par,voice,kind,lo,hi,original,action,reading,expression,suggested_reading
        from audio_occurrence_policy""",
    ]
    sql = "begin isolation level repeatable read read only;"
    for i, q in enumerate(queries):
        fields, tables = q.split(" from ", 1)
        sql += f"select json_build_array({i},{fields}) from {tables};"
    with subprocess.Popen(
        [catalog.HERE / "local-db", "-qAtc", sql + "commit;"],
        stdout=subprocess.PIPE,
        text=True,
    ) as p:
        for line in p.stdout:
            yield json.loads(line)
        require(p.wait() == 0, "Registry query failed")


class Registry:
    def __init__(self, rows):
        self.voices = defaultdict(set)
        self.exact = {}
        self.units = {}
        self.replacements = {}
        self.excluded = set()
        self.paragraphs = {}
        self.rules = defaultdict(lambda: defaultdict(list))
        self.policies = defaultdict(list)
        self.counts = Counter()
        self.revision = None
        for kind, *r in rows:
            if kind == 0:
                (self.revision,) = r
            elif kind == 1:
                campaign, job, sha, lang, v, k, text, unit, attempt, occ = r
                ref = (campaign, job, sha)
                self.voices[lang].add(v)
                if campaign == "sentence-v1":
                    for o in occ:
                        key = (tuple(o["location"]), v, tuple(o["tokens"]))
                        require(
                            key not in self.replacements, "Conflicting replacements"
                        )
                        self.replacements[key] = (
                            o["source_sha"],
                            o["units"],
                            text,
                            ref,
                        )
                else:
                    require(campaign == "original", "Unknown source")
                    self.units[v, unit] = (text, ref, attempt)
                    key = (v, k, text)
                    require(key not in self.exact, "Ambiguous original")
                    self.exact[key] = (ref, attempt)
            elif kind == 2:
                self.excluded.add(tuple(r))
            elif kind == 3:
                self.paragraphs[tuple(r[:4])] = r[4:]
            elif kind == 4:
                self.rules[tuple(r[:4])][r[4]].append(r[5])
            else:
                self.policies[tuple(r[:4]), r[4]].append(r[5:])
        require(self.revision and self.paragraphs, "No active edition")

    def exact_take(self, v, kind, text):
        if kind == "word" and (v, text) in self.excluded:
            return {"state": "excluded"}
        match = self.exact.get((v, kind, text))
        if not match:
            return {"state": "missing"}
        ref, attempt = match
        return {"state": "retry_review" if attempt >= 2 else "process", "take": ref}

    def sentence(self, loc, v, sha, g, cuts):
        tokens = tuple(g["tokens"])
        text = g["text"]
        if g["action"] in ("silent", "receipt_hold"):
            return {"state": g["action"]}
        new = self.replacements.pop((loc, v, tokens), None)
        if new:
            require(
                new[:3] == (sha, g["units"], text), f"Replacement drift {loc} {tokens}"
            )
            return {"state": "process", "take": new[3]}
        exact = self.exact_take(v, "passage", text)
        if "take" in exact:
            return exact
        if len(g["units"]) != 1:
            return {"state": "needs_whole_take"}
        unit = g["units"][0]
        parent = self.units.get((v, unit))
        if not parent or g.get("edited"):
            return {"state": "needs_whole_take"}
        _, ref, attempt = parent
        cut = cuts.get((v, tokens))
        if not cut:
            return {"state": "needs_isolation", "parent": ref}
        approved, c = cut
        if not c.get("master"):
            return {"state": "needs_isolation", "parent": ref}
        require(
            (
                c["location"],
                c["source_sha"],
                c["unit"],
                c["job"],
                c["master"],
                c["text"],
            )
            == (list(loc), sha, unit, *ref[1:], text),
            f"Stale cut {loc}",
        )
        if approved:
            require(
                c.get("human_review") == "split_approved" and c["timeline"] == "base",
                "Invalid approval",
            )
        if (
            not c.get("block_ready_for_listening")
            or c["action"] != "listen"
            or attempt >= 2
        ):
            return {"state": "neighbor_review", "parent": ref}
        a, b = c["range"]
        require(0 <= a < b and c["timeline"] in ("base", "small"), "Invalid cut")
        return {
            "state": "process_cut" if approved else "listen",
            "take": ref,
            "processed_range": [a, b],
            "timeline": c["timeline"],
            "word_starts": c["word_starts"],
        }

    def words(self, v, owners, policies):
        # A reader token must never resolve to competing clips. Collapse overlapping
        # word ownership and quarantine windows before trying an exact lookup.
        windows = [(a, b, "exact", text) for a, b, text in owners]
        for kind, a, b, original, action, reading, expr, suggestion in policies:
            if kind == "word":
                text = {"group": expr, "expand": suggestion, "number": reading}.get(
                    action, reading or original
                )
                windows.append((a, b, action, text))
        clusters = []
        end = -1
        for item in sorted(windows, key=lambda w: w[:2]):
            if not clusters or item[0] >= end:
                clusters.append([])
                end = item[1]
            clusters[-1].append(item)
            end = max(end, item[1])
        for cluster in clusters:
            a = cluster[0][0]
            b = max(x[1] for x in cluster)
            overrides = {x for x in cluster if x[2] != "exact"}
            choices = overrides or set(cluster)
            if len(choices) != 1 or next(iter(choices))[:2] != (a, b):
                yield {
                    "tokens": [a, b],
                    "state": "ambiguous",
                    "requests": sorted(choices, key=str),
                }
                continue
            _, _, action, text = next(iter(choices))
            if action == "context_only" or not text:
                result = {
                    "state": "suppressed"
                    if action == "context_only"
                    else "reading_review"
                }
            else:
                result = self.exact_take(v, "word", text)
                if (
                    action in ("expand", "number", "group")
                    and result["state"] == "process"
                ):
                    result["state"] = "reading_review"
            yield dict(tokens=[a, b], text=text, policy=action, **result)

    def build(self, row):
        book, page, lang, par, raw, cs, starts, offsets = row
        loc = (book, page, lang, par)
        pane, build, sha, lo, hi, holds = self.paragraphs.pop(loc)
        require(
            (digest(raw.encode()), cs[0][2], cs[-1][3]) == (sha, lo, hi),
            f"Page drift {loc}",
        )
        rules = self.rules.pop(loc, defaultdict(list))
        groups = sorted(rules["sentence"], key=lambda g: g["tokens"])
        owners = rules["word_owner"]
        if not groups:
            require(not owners and not rules["edit"], "Missing sentence overlay")
            for a, b in zip(starts, starts[1:] + [len(raw)]):
                text = prompt(raw[a:b], lang)
                units = [
                    u for i, u, _, end in cs if u and i < b and offsets[end - lo] > a
                ]
                groups.append(
                    {
                        "text": text,
                        "tokens": [lo + offsets.index(a), lo + offsets.index(b)],
                        "units": units,
                        "action": "baseline" if WORD.search(text) else "silent",
                    }
                )
            owners = [
                (
                    lo + bisect_right(offsets, m.start()) - 1,
                    lo + bisect_right(offsets, m.end() - 1),
                    prompt(m[0], lang),
                )
                for m in WORD.finditer(raw)
            ]
        cuts = {}
        for mode in ("acoustic", "approved_cut"):
            for c in rules[mode]:
                cuts[c["voice"], tuple(c["tokens"])] = (mode == "approved_cut", c)
        end = lo
        for g in groups:
            a, b = g["tokens"]
            require(
                g.get("source_sha", sha) == sha and end == a < b <= hi,
                f"Sentence drift {loc} {end} {a} {b}",
            )
            end = b
        require(end == hi, f"Incomplete coverage {loc}")
        # A grouped expression owns the same reader tokens for every narrator.
        # Only share its boundaries and text, never another voice's recording.
        grouped = {
            tuple(p)
            for v in self.voices[lang]
            for p in self.policies.get((loc, v), [])
            if p[0] == "word" and p[4] == "group"
        }
        for v in sorted(self.voices[lang]):
            policies = self.policies.pop((loc, v), [])
            words = list(self.words(v, owners, [*policies, *grouped]))
            require(
                all(lo <= w["tokens"][0] < w["tokens"][1] <= hi for w in words),
                "Word outside pane",
            )
            for gap in rules["word_gap"]:
                for *address, a, b in gap["occurrences"]:
                    if tuple(address) == loc:
                        require(
                            any(
                                w["tokens"][0] <= a and w["tokens"][1] >= b
                                for w in words
                            ),
                            f"Lost word gap {loc}",
                        )
            sentences = []
            for g in groups:
                result = self.sentence(loc, v, sha, g, cuts)
                a, b = g["tokens"]
                if g.get("atomic_tokens"):
                    result["atomic_tokens"] = g["atomic_tokens"]
                checks = [
                    p for p in policies if p[0] == "passage" and p[1] < b and p[2] > a
                ]
                if checks:
                    result.update(state="passage_review", checks=checks)
                if holds:
                    result["state"] = "paragraph_hold"
                sentences.append(dict(tokens=[a, b], text=g["text"], **result))
            active = [s for s in sentences if s["state"] != "silent"]
            paragraph = {"tokens": [lo, hi], "state": "blocked"}
            if (
                not holds
                and not any(g["action"] == "receipt_hold" for g in groups)
                and not rules["edit"]
                and not any(p[0] == "passage" for p in policies)
                and len(cs) == 1
            ):
                whole = self.exact_take(v, "passage", prompt(raw, lang))
                if whole["state"] == "process" and not any(
                    s.get("take", [""])[0] == "sentence-v1" for s in active
                ):
                    paragraph.update(whole)
            if (
                "take" not in paragraph
                and active
                and all(s["state"] in ("process", "process_cut") for s in active)
            ):
                paragraph.update(
                    state="process",
                    sequence=[
                        i for i, s in enumerate(sentences) if s["state"] != "silent"
                    ],
                )
            for mode, items in [
                ("sentence", sentences),
                ("word", words),
                ("paragraph", [paragraph]),
            ]:
                self.counts.update(mode + "." + s["state"] for s in items)
            yield {
                "location": loc,
                "voice": v,
                "pane_sha": pane,
                "build": build,
                "source_sha": sha,
                "holds": holds,
                "word_gaps": rules["word_gap"],
                "source_review": rules["source_review"],
                "edits": rules["edit"],
                "words": words,
                "sentences": sentences,
                "paragraph": paragraph,
            }


def main():
    source = (catalog.default / SOURCE).read_bytes()
    require(digest(source) == PINS[SOURCE], "Source drift")
    with closing(snapshot()) as rows:
        registry = Registry(rows)
    print("Loaded", registry.revision)
    with tempfile.TemporaryDirectory(dir=HOME) as tmp:
        out = Path(tmp) / "candidates.jsonl.gz"
        with gzip.GzipFile(str(out), "wb", compresslevel=1, mtime=0) as f:

            def emit(obj):
                f.write(
                    (
                        json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
                        + "\n"
                    ).encode()
                )

            emit(
                {
                    "version": 1,
                    "edition": RUN,
                    "revision": registry.revision,
                    "publish": False,
                }
            )
            for line in source.splitlines():
                for mapping in registry.build(json.loads(line)):
                    emit(mapping)
            require(
                not registry.paragraphs
                and not registry.rules
                and not registry.policies,
                "Unused rules",
            )
            require(
                not registry.replacements,
                f"Unmatched replacements {len(registry.replacements)}",
            )
            emit({"counts": registry.counts})
        out.replace(HOME / out.name)
        print(registry.counts)


if __name__ == "__main__":
    main()
