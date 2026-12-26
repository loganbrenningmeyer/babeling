"""Offline A.5. Suggest pronunciation boundaries, never mutate reader IDs or jobs."""

import argparse
import csv
import json
import re
import tempfile
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path

from reconcile_first import CUTS, encode, rewrite
from repair_first import PINS, RUN, WORD, default, digest, location, prompt, require


# Punctuation is evidence, not proof. These suggestions still require validation.
def route(row, t, edges, offsets):
    issue = row["issue"]
    i = int(row["char_offset"])
    left = t[:i].rstrip()
    right = t[i:].lstrip()
    if issue in CUTS:
        return "dependent", "revisit_cut"
    if issue == "prose_break":
        return "source", "restore_prose"
    if issue == "layout_review":
        return "review", "layout"
    if issue == "foreign_debris":
        return "verify", "spanish_timing"
    if issue == "brace_review":
        if (
            t.count("}") == 1
            and "{" not in t
            and t.rstrip().endswith("}")
            and left.endswith(
                (".”", ".“", ".»", "».", "…“", ".", "”»", "‘“", "’”", ":“")
            )
        ):
            return "source", "terminal_brace"
        return "review", "editorial_braces"
    if issue == "missing_space":
        return "source", "signature_or_verse"
    if (
        row["book"] == "tour-du-monde"
        and i in edges
        and issue in ("name_cut", "sentence_unpunctuated + other")
    ):
        # Only the name and title pairs observed in these frozen translations.
        names = {
            "Fogg": {"de": "Herrn?", "fr": "sieur", "it": "signor", "es": "señor"},
            "Fix": {
                "en": "agent",
                "fr": "agent",
                "de": "Agent",
                "it": "agente",
                "es": "agente",
            },
            "Henrietta": {"en": "The", "de": "Die", "es": "La", "it": "La", "fr": "La"},
        }
        for name, forms in names.items():
            title = forms.get(row["lang"])
            if (
                title
                and re.search(r"\b" + title + r"$", left)
                and re.match(r"['’]?" + name + r"\b", right)
            ):
                return "join", "title_name"
    if issue == "name_cut":
        if i not in edges:
            return "dependent", "protect_name"
        return "review", "name"
    if issue == "possible_merged_slot":
        if i not in offsets or not t[i - 1].isspace():
            return "review", "tight_stop"
        if re.search(
            r"\b(?:etc|bzw|prof|dott|sig|mrs|mme|mlle|sra|srta|drs|hon|rev|fig|vol|pag|chap|str|ave|art|ca|st|ing|incl|esp|geb|bsp|bspw|resp|vgl|ecc|sog|frl)\.$",
            left,
            re.IGNORECASE,
        ):
            return "review", "abbreviation"
        if re.search(r"\b[^\W\d_]{1,3}\.$", left):
            return "review", "short_stop"
        if re.match(r"[A-ZÀ-Ö]\.", right):
            return "review", "initial"
        return "split", "terminal_capital"
    require(i in edges, f"Unexpected reader boundary {row}")
    if issue == "sentence_French dialogue attribution":
        return "verify", "french_attribution"
    if issue == "sentence_hyphen or apostrophe":
        if re.search(r"[.!?]’$", left):
            return "verify", "quotation_end"
        return "review", "apostrophe"
    if issue == "sentence_period + lowercase":
        if left.endswith("..."):
            return "review", "ellipsis"
        return "review", "lowercase_stop"
    if issue.startswith("sentence_colon") and right.startswith(
        ("“", "„", "—", "«", "»", '"', "‘")
    ):
        return "verify", "introduced_speech"
    if issue in (
        "sentence_comma + lowercase",
        "sentence_colon + lowercase",
        "sentence_semicolon + lowercase",
    ):
        if (
            not re.search(r"\w[ \u00a0\u202f]*[,;:]$", left)
            or not right[:1].islower()
            or "\n" in t[i - 2 : i + 1]
        ):
            return "review", "quoted_or_layout_clause"
        return "join", "lowercase_clause"
    if issue.startswith("sentence_unpunctuated"):
        if left.isupper() and right.isupper() and len(WORD.findall(t)) >= 4:
            return "review", "heading"
        return "review", "unpunctuated"
    return "review", "other_clause"


def plan(t, cs, offsets, overlay, flags):
    base = cs[0][2]
    edges = {g["chars"][0] for g in overlay["groups"]}
    lang = overlay["location"][2]
    add = set()
    remove = set()
    decisions = []
    for r in flags:
        i = int(r["char_offset"])
        if (
            i not in edges
            and r["issue"].startswith("sentence_")
            and overlay.get("merged")
        ):
            action, reason = "dependent", "prior_merge"
        else:
            action, reason = route(r, t, edges, offsets)
        if (
            i in edges
            and r["issue"].startswith("sentence_")
            and any(
                a < i < b and WORD.fullmatch(v) for a, b, v in overlay["edits"].values()
            )
        ):
            action, reason = "join", "protect_edited_word"
        if action in ("join", "split"):
            require(i in offsets and 0 < i < len(t), "Unsafe offset")
            (add if action == "split" else remove).add(i)
        decisions.append((r, action, reason))
    require(not add & edges and remove <= edges, "Conflicting changes")
    limits = sorted((edges - remove) | add | {len(t)})
    changes = list(overlay["edits"].values())
    require(
        not any(a < i < b for a, b, _ in changes for i in limits), "Cut inside edit"
    )
    fixed, _ = rewrite(t, changes)
    groups = []
    for a, b in pairwise(limits):
        edits = [(x - a, y - a, v) for x, y, v in changes if a <= x < b and y <= b]
        phrase = prompt(rewrite(t[a:b], edits)[0], lang)
        lo, hi = base + offsets.index(a), base + offsets.index(b)
        spans = [(u, j, k) for _, u, j, k in cs if u and j < hi and k > lo]
        groups.append(
            {
                "chars": [a, b],
                "tokens": [lo, hi],
                "text": phrase,
                "units": [u for u, j, k in spans],
                "shares_audio": any(j < lo or k > hi for u, j, k in spans),
                "changed": a in add or b in add or any(a < i < b for i in remove),
            }
        )
    require(limits[0] == 0 and groups[-1]["tokens"][1] == cs[-1][-1], "Coverage")
    require(
        WORD.findall(prompt(fixed, lang))
        == [w for g in groups for w in WORD.findall(g["text"])],
        f"Word drift {overlay['location']} {fixed[:180]} {limits}",
    )
    require(
        all(a["tokens"][1] == b["tokens"][0] for a, b in pairwise(groups)), "Token gap"
    )
    return decisions, groups


def load_lines(p):
    with p.open() as f:
        yield from map(json.loads, f)


def build(root, out):
    src = root / "status-reconciliation"
    meta = json.loads((src / "manifest.json").read_text())
    require(meta["run"] == RUN and meta["pins"] == PINS, "Wrong reconciliation")
    for path, h in [(root / n, v) for n, v in PINS.items()] + [
        (src / n, meta["hashes"][n]) for n in ["overlay.jsonl", "findings.csv"]
    ]:
        require(digest(path.read_bytes()) == h, str(path))
    flags = defaultdict(list)
    with (src / "findings.csv").open() as f:
        for r in csv.DictReader(f):
            if r["disposition"] == "review":
                flags[location(r)].append(r)
    original = {
        tuple(p["location"]): p
        for p in load_lines(src / "overlay.jsonl")
        if tuple(p["location"]) in flags
    }
    old = defaultdict(list)
    phase = root / "phase-a3"
    m = json.loads((phase / "manifest.json").read_text())
    require(m["run"] == RUN, "A.3 run")
    for name in ("regeneration.jsonl", "non_split.jsonl"):
        require(digest((phase / name).read_bytes()) == m["hashes"][name], "A.3 drift")
        for d in load_lines(phase / name):
            if "occurrence" in d:
                o = d["occurrence"]
                old[tuple(o[:4])].append((d["id"], o[4:6], name))
            else:
                for o in d["occurrences"]:
                    old[tuple(o["location"])].append((d["id"], o["tokens"], name))
    routed = []
    prior = []
    cleanup = []
    impacts = Counter()
    paragraph_counts = Counter()
    previous = {}
    dependencies = set()
    with (out / "proposals.jsonl").open("w") as f:
        for book, page, lang, par, t, cs, s, o in load_lines(
            root / "split-audit/verified.jsonl"
        ):
            loc = (book, page, lang, par)
            before = previous.get((book, lang))
            previous[book, lang] = {
                "location": loc,
                "source_sha": digest(t.encode()),
                "tail": t[-150:],
                "last_unit": cs[-1][1],
            }
            if loc not in flags:
                continue
            p = original.pop(loc)
            require(digest(t.encode()) == p["source_sha"], "Source drift")
            dec, groups = plan(t, cs, o, p, flags.pop(loc))
            linked = any(
                r["issue"] in ("prose_break", "layout_review") for r, _, _ in dec
            )
            if linked:
                require(before is not None, "Missing neighbor")
                for r, _, _ in dec:
                    if r["issue"] in ("prose_break", "layout_review"):
                        require(
                            r["detail"]
                            == f"previous page {before['location'][1]} par {before['location'][3]}",
                            "Neighbor drift",
                        )
            risks = sorted({reason for g in p["groups"] for reason in g["reasons"]})
            blockers = sorted(
                {reason for _, act, reason in dec if act in ("review", "source")}
                | ({"receipt_exception"} if "receipt_exception" in risks else set())
            )
            impacted = old[loc] + (old[tuple(before["location"])] if linked else [])
            dependencies.update(key for key, *_ in impacted)
            for pos in [loc, tuple(before["location"])] if linked else [loc]:
                for key, span, name in old[pos]:
                    prior.append(
                        {
                            "id": key,
                            "file": name,
                            "location": pos,
                            "tokens": span,
                            "trigger": loc,
                        }
                    )
            paragraph_counts["all"] += 1
            if not blockers:
                paragraph_counts["without_source_or_policy_hold"] += 1
            for g in groups:
                if not g["changed"]:
                    continue
                if not WORD.search(g["text"]):
                    kind = "silent"
                elif len(g["units"]) > 1:
                    kind = "continuous_take_check"
                elif g["shares_audio"]:
                    kind = "isolation_check"
                elif len(g["units"]) == 1:
                    kind = "check_existing"
                else:
                    kind = "missing_audio"
                g["next_check"] = kind
                impacts[kind] += 1
            for r, _, reason in dec:
                if reason == "terminal_brace":
                    j = len(t.rstrip()) - 1
                    require(
                        t[j] == "}" and WORD.findall(t[:j]) == WORD.findall(t),
                        "Unexpected lexical change",
                    )
                    cleanup.append(
                        {
                            "location": loc,
                            "finding": int(r["finding"]),
                            "source_sha": p["source_sha"],
                            "edit": [j, j + 1, ""],
                            "status": "verify_source_before_use",
                        }
                    )
                    require(
                        t.rstrip().endswith("}")
                        and t[int(r["char_offset"]) :].strip() == "}",
                        "Brace drift",
                    )
            print(
                encode(
                    {
                        "location": loc,
                        "source_sha": p["source_sha"],
                        "before": before if linked else None,
                        "edits": p["edits"],
                        "original_edges": s,
                        "proposed_groups": groups,
                        "risks": risks,
                        "blockers": blockers,
                        "decisions": [[int(r["finding"]), a, b] for r, a, b in dec],
                        "recheck_prior": impacted,
                        "status": "proposal_only",
                        "allow_split_retry": False,
                    }
                ),
                file=f,
            )
            for r, action, reason in dec:
                routed.append(dict(action=action, reason=reason, **r))
    require(
        not flags
        and not original
        and len(routed)
        == meta["findings"]["review"]
        == len({r["finding"] for r in routed}),
        "Missing decisions",
    )
    routed.sort(key=lambda r: int(r["finding"]))

    def save(name, rows):
        with (out / name).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(routed[0]))
            w.writeheader()
            w.writerows(rows)

    save("routes.csv", routed)
    with (out / "cleanup.jsonl").open("w") as f:
        for item in cleanup:
            print(encode(item), file=f)
    with (out / "recheck.jsonl").open("w") as f:
        for v in prior:
            print(encode(v), file=f)
    samples = defaultdict(list)
    for r in routed:
        samples[r["reason"], r["lang"]].append(r)
    save(
        "sample.csv",
        [
            r
            for batch in samples.values()
            for r in sorted(batch, key=lambda r: digest(r["finding"].encode()))[:2]
        ],
    )
    report = {
        "run": RUN,
        "source_snapshot": meta["snapshot"],
        "planner": digest(Path(__file__).read_bytes()),
        "actions": Counter(r["action"] for r in routed),
        "reasons": Counter(r["reason"] for r in routed),
        "prior_ids_to_check": len(dependencies),
        "paragraphs": paragraph_counts,
        "changed_group_checks": impacts,
        "hashes": {p.name: digest(p.read_bytes()) for p in out.iterdir()},
    }
    (out / "manifest.json").write_text(json.dumps(report, indent=2))
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    dest = parser.parse_args().destination.resolve()
    if dest.exists():
        parser.error("Use a fresh destination")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        build(default, Path(tmp))
        Path(tmp).rename(dest)
