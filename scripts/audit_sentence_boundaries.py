"""Audit within-paragraph slots in a catalog release. Run from the repo root."""
import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

ABBREVIATIONS = {
    "en": r"Mr|Mrs|Ms|Dr|Prof|St",
    "es": r"Sr|Sra|Srta|Dr|Dña|Ud|Vd",
    "fr": r"M|Mr|Mrs|Mme|Mlle|Dr|St|Ste",
    "de": r"Hr|Fr|Dr|Prof|Nr|bzw",
    "it": r"Sig|Sigg|Dott|Prof|S",
}


def signal(left, right, lang):
    left, right = left.strip(), right.strip()
    if not left or not right:
        return "empty slot"
    if all(not char.isalnum() for char in left) or all(not char.isalnum() for char in right):
        return "isolated punctuation"
    if re.search(r"\b(?:" + ABBREVIATIONS[lang] + r")\.$", left) and right[0].isupper():
        return "abbreviated title"
    if left[-1] in ";,:":
        kind = {";": "semicolon", ",": "comma", ":": "colon"}[left[-1]]
        return kind + (" + lowercase" if right[0].islower() else " + other")
    if left[-1].isalpha() and right[0].islower():
        return "unpunctuated + lowercase"
    if lang == "fr" and re.match(r"^-(?:vous|nous|tu|il|elle|ils|elles|on|t-il|t-elle)\b", right, re.I) and left[-1].isalpha():
        return "French verb and pronoun"
    if lang == "fr" and re.search(r"[!?][»”’\"]?$", left) and re.match(
        r"^(?:dit|demanda|répondit|reprit|cria|murmura|ajouta|s[’']écria)-?(?:t-)?(?:il|elle|on)?\b", right
    ):
        return "French dialogue attribution"
    if left[-1] in "-’'" or right.startswith("-") and right[1:2].islower():
        return "hyphen or apostrophe"
    if left.endswith(".") and right[0].islower():
        return "period + lowercase"
    if left[-1].isalnum():
        return "unpunctuated + other"
    return ""


def load(path):
    return json.loads(path.read_text())


def audit(selection, out, corrections):
    replacements = {(r["book"], r["page"], r["lang"], r["par"], r["sent"]): r["new"]
                    for r in corrections}
    out.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    with (out / "boundaries.tsv").open("w") as file:
        writer = csv.writer(file, delimiter="\t")
        writer.writerow(["book", "page", "paragraph_id", "left_id", "right_id", "source",
                         "source_signal", "target_signals", "left_source", "right_source",
                         "target_example"])
        for book in selection:
            folder = Path(book["bundle"])
            manifest = load(folder / "manifest.json")
            source = book["source"]
            targets = book["targets"]
            counts["books"] += 1
            for page in range(1, manifest["pages"] + 1):
                counts["pages"] += 1
                by_language = {}
                for lang in [source, *targets]:
                    path = folder / "pages" / f"{page:05}" / f"{lang}.json"
                    paragraphs = load(path)["paragraphs"]
                    slots = {}
                    for par in paragraphs:
                        for sent in par["sentences"]:
                            key = par["par_id"], sent["sent_id"]
                            slots[key] = replacements.get((book["id"], page, lang, *key), sent["target"])
                    by_language[lang] = slots
                original = by_language[source]
                assert all(slots.keys() == original.keys() for slots in by_language.values())
                keys = list(original)
                for a, b in zip(keys, keys[1:]):
                    if a[0] != b[0]:
                        continue
                    counts["source_boundaries"] += 1
                    counts["translated_boundaries"] += len(targets)
                    flags = {lang: signal(slots[a], slots[b], lang) for lang, slots in by_language.items()}
                    if not any(flags.values()):
                        continue
                    affected = {l: flags[l] for l in targets if flags[l]}
                    example = next(iter(affected), None)
                    writer.writerow([book["id"], page, a[0], a[1], b[1], source, flags[source],
                                     json.dumps(affected, ensure_ascii=False), original[a][-160:],
                                     original[b][:160], (by_language[example][a][-100:] + " | " +
                                     by_language[example][b][:100]) if example else ""])
    (out / "coverage.json").write_text(json.dumps(counts, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("selection", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--corrections", type=Path)
    args = parser.parse_args()
    audit(load(args.selection), args.output, load(args.corrections) if args.corrections else [])
