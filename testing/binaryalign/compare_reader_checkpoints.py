"""Compare both reader panes after Babeling's phrase and reverse-link repairs."""

import argparse
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict
from itertools import permutations
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# Use Babeling's inference package even in an environment with the training repo installed.
sys.path[:0] = [
    str(ROOT / p)
    for p in (
        "packages/binaryalign/src",
        "packages/babeling-nlp/src",
        "services/api/src",
    )
]
os.environ.setdefault("BABELING_PROMPTS_DIR", str(ROOT / "services/api/prompts"))
os.environ["BABELING_ALIGN_BACKEND"] = "local"

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from api.services import binaryalign_model
from api.schemas.align import AlignRequest
from api.services import aligner as service
from babeling_nlp.align import Aligner

LANGUAGES = ("en", "fr", "es", "it", "de")
MARK = re.compile(r"\[(\w+):([^\]]+)\]")


def parse_example(marked, segmenter):
    """Resolve marked character ranges against the exact tokens used for inference."""
    text = ""
    ranges = []
    cursor = 0
    for match in MARK.finditer(marked):
        text += marked[cursor : match.start()]
        start = len(text)
        text += match[2]
        ranges.append((match[1], start, len(text)))
        cursor = match.end()
    text += marked[cursor:]
    words, spaces = segmenter.tokenize_with_spaces(text)
    assert "".join(w + s for w, s in zip(words, spaces)) == text
    offsets = []
    cursor = 0
    for word, space in zip(words, spaces):
        offsets.append((cursor, cursor + len(word)))
        cursor += len(word) + len(space)
    groups = {}
    for key, start, end in ranges:
        ids = [i for i, (a, b) in enumerate(offsets) if start <= a and b <= end]
        if not ids or offsets[ids[0]][0] != start or offsets[ids[-1]][1] != end:
            raise ValueError(
                f"Reference crosses token boundaries: {text[start:end]!r} in {words}"
            )
        groups.setdefault(key, []).extend(ids)
    return dict(text=text, words=words, groups=groups)


def score(src, tgt, cases, maps):
    taps = []
    for sent_id, (title, examples) in enumerate(cases):
        source, target = examples[src], examples[tgt]
        si = maps.src.sent_to_word_ids[sent_id]
        ti = maps.tgt.sent_to_word_ids[sent_id]
        assert [maps.src.words[i] for i in si] == source["words"]
        assert [maps.tgt.words[i] for i in ti] == target["words"]
        for key, source_ids in source["groups"].items():
            ref = [ti[j] for j in target["groups"].get(key, [])]
            for i in source_ids:
                shown = maps.align.src_to_tgt.get(si[i], [])
                assert set(shown) <= set(ti)
                taps.append(
                    dict(
                        case=title,
                        key=key,
                        source_word=source["words"][i],
                        source_index=i,
                        expected=[ti.index(j) for j in ref],
                        actual=[ti.index(j) for j in shown],
                        target_words=target["words"],
                        kind="empty"
                        if not ref
                        else "phrase"
                        if len(source_ids) > 1 or len(ref) > 1
                        else "single",
                    )
                )
    return taps


KINDS = ("single", "phrase", "empty")
NAMES = {"single": "Literal", "phrase": "Whole phrase", "empty": "Correct blank"}
PASSAGES = HERE / "reader_checkpoint_passages.txt"
PHRASES = HERE / "reader_checkpoint_headwords.json"


def load_pages(path):
    text = "\n".join(
        l
        for l in path.read_text(encoding="utf-8").splitlines()
        if not l.startswith("#")
    )
    cases = []
    for block in text.strip().split("\n\n"):
        title, *rows = block.splitlines()
        versions = {}
        for row in rows:
            lang, marked = row.split(" ", 1)
            versions[lang] = parse_example(marked, service.get_segmenter(lang))
        if set(versions) != set(LANGUAGES) or title in {case for case, _ in cases}:
            raise ValueError(f"Invalid passage: {title}")
        cases.append((title, versions))
    return cases


def pane_taps(src, tgt, cases, maps):
    inverse_view = SimpleNamespace(
        src=maps.tgt,
        tgt=maps.src,
        align=SimpleNamespace(src_to_tgt=maps.align.tgt_to_src),
    )
    for pane, a, b, view in (
        ("source", src, tgt, maps),
        ("translation", tgt, src, inverse_view),
    ):
        for tap in score(a, b, cases, view):
            yield {**tap, "direction": f"{src}-{tgt}", "pane": pane}


def evaluate(model, cutoff, cases):
    original = model.align
    result = []
    for src, tgt in permutations(LANGUAGES, 2):
        req = AlignRequest(
            src_lang=src,
            tgt_lang=tgt,
            paragraphs=[
                dict(
                    par_id=0,
                    sentences=[
                        dict(sent_id=i, source=v[src]["text"], target=v[tgt]["text"])
                        for i, (_, v) in enumerate(cases)
                    ],
                )
            ],
        )
        raw_taps = []

        def predict(*args, **kwargs):
            kwargs["threshold"] = cutoff
            raw = original(*args, **kwargs)
            raw_taps.extend(pane_taps(src, tgt, cases, raw))
            return raw

        # The endpoint still builds its own request masks, reverse candidates and final maps.
        with (
            patch.object(binaryalign_model, "_local_aligner", return_value=model),
            patch.object(model, "align", predict),
        ):
            final = service.align_reader(req)
        if (
            req.selective_reverse
            and final.reader_alignment_version != service.READER_ALIGNMENT_VERSION
        ):
            raise RuntimeError(
                f"Reader reverse-link processing incomplete for {src}-{tgt}"
            )
        for before, after in zip(
            raw_taps, pane_taps(src, tgt, cases, final), strict=True
        ):
            result.append({**after, "raw": before["actual"]})
    return result


def identity(tap):
    return tuple(tap[k] for k in ("direction", "pane", "case", "key", "source_index"))


def exact(tap, stage="actual"):
    return set(tap[stage]) == set(tap["expected"])


def metrics(taps):
    counts = Counter()
    for t in taps:
        k = t["kind"]
        counts[k] += 1
        counts[k + "_exact"] += exact(t)
        counts[k + "_raw"] += exact(t, "raw")
        counts["extra"] += bool(set(t["actual"]) - set(t["expected"]))
    return counts


def paired_interval(base, candidate, kind, titles):
    # Resample whole parallel passages. Directions and taps from one passage travel together.
    delta, count = Counter(), Counter()
    for a, b in zip(base, candidate, strict=True):
        if a["kind"] == kind:
            count[a["case"]] += 1
            delta[a["case"]] += int(exact(b)) - int(exact(a))
    draws = np.random.default_rng(712).integers(len(titles), size=(3000, len(titles)))
    den = np.array([count[t] for t in titles])[draws].sum(axis=1)
    num = np.array([delta[t] for t in titles])[draws].sum(axis=1)
    valid = den > 0
    if not valid.any():
        return "n/a"
    lo, hi = np.percentile(100 * num[valid] / den[valid], [2.5, 97.5])
    return f"{lo:+.1f} to {hi:+.1f}"


def display(tap, ids):
    return " ".join(tap["target_words"][i] for i in sorted(ids)) or "∅"


def report(results, paths, out, cases, dictionary):
    base_name, *candidates = results
    base = results[base_name]
    ids = list(map(identity, base))
    totals = {name: metrics(taps) for name, taps in results.items()}
    lines = [
        "# Babeling reader checkpoint comparison",
        "",
        f"{len(cases)} authored parallel passages, 20 translation directions, both panes. "
        f"Each configuration receives the same {len(base):,} annotated taps. "
        "The direction names give the source and translation languages. Rates pool annotated taps.",
        "",
        f"Phrase dictionary: {dictionary}",
        "",
    ]
    for name, path in paths.items():
        lines.append(f"- {name}: {path}")
    lines += [
        "",
        "| Configuration | Exact literal | Exact phrase | Correct blank | Taps with extra words |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, m in totals.items():
        cols = [
            f"{m[k + '_exact']}/{m[k]} ({100 * m[k + '_exact'] / m[k]:.1f}%)"
            for k in KINDS
        ]
        lines.append(
            "| "
            + " | ".join([name, *cols, f"{100 * m['extra'] / len(base):.1f}%"])
            + " |"
        )
    lines += [
        "",
        "### Change from deployment",
        "",
        "Each cell gives the change in percentage points and a passage-bootstrap 95% interval. "
        "These intervals describe variation within this small authored suite.",
        "",
        "| Candidate | Literal | Phrase | Blank |",
        "|---|---:|---:|---:|",
    ]
    titles = [title for title, _ in cases]
    for name in candidates:
        taps = results[name]
        if list(map(identity, taps)) != ids:
            raise ValueError("Tap identities differ between runs")
        vals = []
        for k in KINDS:
            m, b = totals[name], totals[base_name]
            diff = 100 * (m[k + "_exact"] - b[k + "_exact"]) / b[k]
            vals.append(f"{diff:+.1f} ({paired_interval(base, taps, k, titles)})")
        lines.append("| " + " | ".join([name, *vals]) + " |")

    lines += ["", "### Interpretation", ""]
    for k in KINDS:
        top = max(m[k + "_exact"] for m in totals.values())
        leaders = ", ".join(n for n, m in totals.items() if m[k + "_exact"] == top)
        lines.append(f"- {NAMES[k]} leader: {leaders}.")
    for name in candidates:
        d = [
            totals[name][k + "_exact"] - totals[base_name][k + "_exact"] for k in KINDS
        ]
        if min(d) >= 0 and max(d) > 0:
            msg = "improves at least one exact-highlight category and holds or improves the other two"
        elif max(d) <= 0:
            msg = "shows no exact-highlight advantage over deployment on this suite"
        else:
            msg = (
                "trades gains in "
                + ", ".join(NAMES[k] for k, x in zip(KINDS, d) if x > 0)
                + " for losses in "
                + ", ".join(NAMES[k] for k, x in zip(KINDS, d) if x < 0)
            )
        lines.append(f"- {name} {msg}.")
    lines += [
        "",
        "### Effect of the reader repairs",
        "",
        "Net additional exact taps after phrase filling and selective reverse links:",
        "",
        "| Configuration | Literal | Phrase | Blank |",
        "|---|---:|---:|---:|",
    ]
    for name, m in totals.items():
        lines.append(
            "| "
            + " | ".join(
                [name, *[f"{m[k + '_exact'] - m[k + '_raw']:+d}" for k in KINDS]]
            )
            + " |"
        )
    lines += [
        "",
        "Changed taps are listed in changes.csv. Scores by direction and pane are in directions.csv. "
        "The omission probes deliberately vary whether a detail is expressed. Their frequency here "
        "does not estimate how often readers encounter omissions in books.",
    ]
    out.mkdir(parents=True, exist_ok=True)
    with (out / "changes.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "candidate",
                "direction",
                "pane",
                "passage",
                "kind",
                "tap",
                "tap_index",
                "expected",
                "deployed",
                "candidate_shown",
                "expected_ids",
                "deployed_ids",
                "candidate_ids",
                "deployed_exact",
                "candidate_exact",
            ]
        )
        for name in candidates:
            for a, b in zip(base, results[name], strict=True):
                if set(a["actual"]) != set(b["actual"]):
                    writer.writerow(
                        [
                            name,
                            a["direction"],
                            a["pane"],
                            a["case"],
                            a["kind"],
                            a["source_word"],
                            a["source_index"],
                            display(a, a["expected"]),
                            display(a, a["actual"]),
                            display(b, b["actual"]),
                            a["expected"],
                            a["actual"],
                            b["actual"],
                            exact(a),
                            exact(b),
                        ]
                    )
    with (out / "directions.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["config", "direction", "pane", "kind", "taps", "raw_exact", "reader_exact"]
        )
        for name, taps in results.items():
            groups = defaultdict(list)
            for t in taps:
                groups[t["direction"], t["pane"]].append(t)
            for (d, p), group in groups.items():
                m = metrics(group)
                for k in KINDS:
                    writer.writerow(
                        [name, d, p, k, m[k], m[k + "_raw"], m[k + "_exact"]]
                    )
    lines += ["", "### Examples to review", ""]
    for name in candidates:
        changes = [
            (a, b)
            for a, b in zip(base, results[name], strict=True)
            if exact(a) != exact(b)
        ]
        for kind in ("phrase", "empty"):
            for improved in (True, False):
                match = next(
                    (
                        (a, b)
                        for a, b in changes
                        if a["kind"] == kind and exact(b) == improved
                    ),
                    None,
                )
                if match:
                    a, b = match
                    lines.append(
                        f"- {name}, {a['direction']}, {a['pane']} pane, {a['case']}: "
                        f"tapping *{a['source_word']}* expects **{display(a, a['expected'])}**. "
                        f"Deployed showed “{display(a, a['actual'])}”; candidate shows “{display(b, b['actual'])}”."
                    )
    fig, ax = plt.subplots(figsize=(9, 4.6), layout="constrained")
    centers = np.arange(len(KINDS))
    width = 0.8 / len(results)
    for i, (name, m) in enumerate(totals.items()):
        ax.bar(
            centers + (i - (len(results) - 1) / 2) * width,
            [100 * m[k + "_exact"] / m[k] for k in KINDS],
            width=width,
            label=name,
        )
    ax.set(
        xticks=centers,
        xticklabels=[NAMES[k] for k in KINDS],
        ylim=(0, 100),
        ylabel="Exact highlights (%)",
        title="Babeling reader taps after phrase and reverse-link repairs",
    )
    ax.legend(
        loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=min(3, len(results))
    )
    fig.savefig(out / "reader-highlights.png", dpi=160)
    plt.close(fig)
    text = "\n".join(lines) + "\n"
    (out / "report.md").write_text(text, encoding="utf-8")
    print(text)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--current", type=Path, required=True)
    p.add_argument("--candidate", type=Path, required=True)
    p.add_argument("--candidate-cutoffs", type=float, nargs="+", default=[0.5, 0.65])
    p.add_argument(
        "--dictionary",
        type=Path,
        help="Override the passage-specific dictionary fixture with Babeling's definitions SQLite file",
    )
    p.add_argument(
        "--output",
        type=Path,
        default=ROOT / "testing/binaryalign/reader-comparison-output",
    )
    p.add_argument("--backbone", default="microsoft/mdeberta-v3-base")
    p.add_argument(
        "--device",
        choices=["cpu", "cuda", "mps"],
        default="cuda" if torch.cuda.is_available() else "cpu",
    )
    args = p.parse_args()
    for path in (args.current, args.candidate, args.dictionary):
        if path is not None and not path.is_file():
            p.error(f"Missing file: {path}")
    if any(not 0 < c <= 1 for c in args.candidate_cutoffs):
        p.error("Cutoffs must be in (0, 1]")
    cases = load_pages(PASSAGES)
    if args.dictionary:
        for lang in LANGUAGES:
            if not service.verb_phrases(args.dictionary, lang):
                p.error(f"Dictionary has no verb phrases for {lang}")
        lookup = patch.object(service, "DB_PATH", args.dictionary)
    else:
        fixture = json.loads(PHRASES.read_text(encoding="utf-8"))
        lookup = patch.object(
            service, "verb_phrases", side_effect=lambda db, lang: fixture[lang]
        )
    results, paths = {}, {}
    with lookup, torch.inference_mode():
        for name, path, cutoffs in [
            ("current", args.current, [0.025]),
            ("candidate", args.candidate, dict.fromkeys(args.candidate_cutoffs)),
        ]:
            model = Aligner(args.backbone, str(path))
            model.binaryalign.model.to(args.device)
            for cutoff in cutoffs:
                label = f"{name} @ {cutoff:g}"
                paths[label] = path
                print(f"Evaluating {label} on {args.device}", flush=True)
                results[label] = evaluate(model, cutoff, cases)
            del model
    report(results, paths, args.output, cases, str(args.dictionary or PHRASES.name))


if __name__ == "__main__":
    main()
