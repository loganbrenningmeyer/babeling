"""Build immutable local comparison artifacts outside every production campaign."""

import argparse
import csv
import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path

from arabic import scan
from prepare import here, root, roster

from .evaluate import Comparison
from .plan import LIMIT, reconcile
from .policies import adapter

OUT = root / "outputs/pronunciation-v2/stage1"


def build(lang):
    base = root / "work" / ("catalog-portuguese" if lang == "pt" else "catalog-eight")
    rows, missing = scan(base, roster(), lang)
    adapt = adapter(lang)
    folder = OUT / lang
    folder.mkdir(exist_ok=True, parents=True)
    counts = Counter()
    reasons = Counter()
    sha = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp) / "snapshot"
        path.mkdir()
        with (
            (path / "plan.jsonl").open("wb") as f,
            (path / "comparison.csv").open("w", newline="") as comparison,
            (path / "review.csv").open("w", newline="") as review,
        ):
            paired = Comparison(csv.writer(comparison))
            writer = csv.writer(review)
            writer.writerow(
                ["location", "scope", "start", "end", "reason", "target_sha"]
            )
            for r in reconcile(lang, rows, adapt):
                paired.apply(lang, r)
                data = (
                    json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n"
                ).encode()
                f.write(data)
                sha.update(data)
                counts["sentences"] += 1
                if r["legacy_passages"] is not None:
                    counts["legacy_comparable"] += 1
                    counts["legacy_multipart"] += int(r["legacy_passages"] > 1)
                for kind, items in [
                    ("sentence", [r]),
                    ("word", r["words"]),
                    ("narration", r["narration"]),
                ]:
                    for u in items:
                        problems = u["holds"]
                        for reason in problems:
                            reasons[reason] += 1
                            writer.writerow(
                                [
                                    r["location"],
                                    kind,
                                    *u.get("span", [0, len(r["text"])]),
                                    reason,
                                    r["target_sha"],
                                ]
                            )
                        counts[
                            "sentence_" + r["status"]
                            if kind == "sentence"
                            else kind
                            + ("_held" if problems or r["holds"] else "_candidate")
                        ] += 1
        files = [
            *(
                Path(__file__).parent / n
                for n in (
                    "__main__.py",
                    "policies.py",
                    "plan.py",
                    "refine.py",
                    "evaluate.py",
                    "run",
                )
            ),
            *(
                here / n
                for n in (
                    "arabic.py",
                    "expansion.py",
                    "expansion_readings.py",
                    "reviewed-prompts.json",
                    "ja_expansion.py",
                    "japanese.py",
                    "prepare.py",
                )
            ),
        ]
        summary = {
            "variant": "v2",
            "stage": "1B",
            "comparison": paired.totals,
            "language": lang,
            "launchable": False,
            "missing_pages": missing,
            "catalog_complete": not missing,
            "plan_sha": sha.hexdigest(),
            "counts": counts,
            "reasons": reasons,
            "policy": {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files
            },
        }
        raw = json.dumps(summary, sort_keys=True, indent=2) + "\n"
        (path / "summary.json").write_text(raw)
        dest = folder / hashlib.sha256(raw.encode()).hexdigest()
        if not dest.exists():
            path.rename(dest)
        else:
            import filecmp

            for file in path.iterdir():
                if not filecmp.cmp(file, dest / file.name, shallow=False):
                    raise ValueError("Existing snapshot differs: " + str(dest))
        print(dest, flush=True)
        return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("language", choices=[*LIMIT, "all"])
    parser.add_argument(
        "--stage",
        choices=("1b", "2a", "2b", "4", "4b", "4c", "4d", "4e", "4f", "4g"),
        default="1b",
    )
    parser.add_argument("--base", type=Path, help="Frozen 4F catalog for stage 4g")
    args = parser.parse_args()
    if args.stage == "4g":
        if args.language != "all" or not args.base:
            parser.error("use all --stage 4g --base PATH_TO_4F")
        from .stage4g import build as group_catalog

        group_catalog(args.base.resolve())
        return
    if args.base:
        parser.error("--base only applies to 4g")
    paths = []
    for lang in LIMIT if args.language == "all" else [args.language]:
        paths.append(build(lang))
    if args.stage in ("2a", "2b", "4", "4b", "4c", "4d", "4e", "4f"):
        from .stage2a import build as analyze

        stage = analyze(paths)
        if args.stage in ("4", "4b", "4c", "4d", "4e", "4f"):
            from .stage4 import build as finalize

            finalize(
                stage,
                reviewed=args.stage == "4b",
                retried=args.stage == "4c",
                context=args.stage == "4d",
                assessed=args.stage == "4e",
                focused=args.stage == "4f",
            )
        if args.stage == "2b":
            from .stage2b import build as prepare_queue

            prepare_queue(stage)


if __name__ == "__main__":
    main()
