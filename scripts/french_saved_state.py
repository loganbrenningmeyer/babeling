"""Local dry run against a resolved French repair and a JSON array of glossary_items rows.

Supply shared-edition rows in database snake_case, including context_alignment.
No database access, row updates or migration SQL. Report row offsets and risk
categories only. Saved local highlight positions must remain tied to their
stored slices. A successful sample does not establish snapshot completeness.
"""

import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path


def load(root, pointer):
    path = (root / pointer["key"]).resolve()
    if not path.is_relative_to((root / "offline").resolve()):
        raise ValueError("Unexpected path outside offline candidate")
    blob = path.read_bytes()
    if (
        len(blob) != pointer["bytes"]
        or hashlib.sha256(blob).hexdigest() != pointer["sha256"]
    ):
        raise ValueError("Invalid candidate object")
    return blob


def integer(value):
    if type(value) is not int or value < 0:
        raise ValueError("Expected nonnegative integer")
    return value


def inspect_row(row, page, mapping):
    """Compare saved occurrence identity, highlight anchors and surrounding slices."""
    src, tgt = row["src_lang"], row["tgt_lang"]
    direction = page["directions"][f"{src}-{tgt}"]
    key = f"{tgt}-{src}" if direction["reverse"] else f"{src}-{tgt}"
    alignment = page["alignments"][key]
    flags = set()
    highlights = {}
    for side, lang in (("src", src), ("tgt", tgt)):
        pane = alignment[
            ("src" if side == "tgt" else "tgt") if direction["reverse"] else side
        ]

        def project(old, label, lang=lang, pane=pane):
            integer(old)
            new = mapping[lang][old] if lang in mapping else old
            if new is None:
                flags.add(label + "_removed")
            elif integer(new) >= len(pane["words"]):
                raise ValueError("Invalid token")
            elif old != new:
                flags.add(label + "_shifted")
            return new

        for level, prefix in (("sentence", "sent"), ("paragraph", "par")):
            slice_data = row["context_alignment"][level][side]
            ids = slice_data["global_word_ids"]
            words = slice_data["words"]
            if (
                not ids
                or len(words) != len(ids)
                or len(slice_data["spaces"]) != len(ids)
            ):
                raise ValueError("Inconsistent saved slice")
            current = pane[prefix + "ToWordIds"][str(integer(row[prefix + "_id"]))]
            text = "".join(pane["words"][i] + pane["spaces"][i] for i in current)
            if text != row[side + "_" + level]:
                flags.add(side + "_" + level + "_changed")
            projected = [project(i, side + "_context") for i in ids]
            if (
                projected != current
                or words != [pane["words"][i] for i in current]
                or slice_data["spaces"] != [pane["spaces"][i] for i in current]
            ):
                flags.add(side + "_" + level + "_slice_changed")
            for role in ("highlighted", "partner"):
                selected = (
                    slice_data[role + "_local_word_ids"]
                    if role == "highlighted"
                    else (slice_data.get("partner_local_word_ids") or [])
                )
                anchors = [
                    project(ids[integer(i)], side + "_" + role) for i in selected
                ]
                if any(i not in current for i in anchors):
                    flags.add(side + "_" + role + "_outside_slice")
                if highlights.setdefault((side, role), anchors) != anchors:
                    flags.add(side + "_" + role + "_inconsistent")
    anchor = project(row["word_id"], "word_id")
    if anchor not in pane["sentToWordIds"][str(row["sent_id"])]:
        flags.add("word_id_outside_sentence")
    if anchor not in current:
        flags.add("word_id_outside_paragraph")
    focus = highlights["tgt", "highlighted"]
    if not focus:
        flags.add("missing_target_highlight")
    links = alignment["align"]["srcToTgt" if direction["reverse"] else "tgtToSrc"]
    if any(
        set(links.get(str(i), [])) != set(highlights["src", "highlighted"])
        for i in focus
    ):
        flags.add("source_links_changed")
    return sorted(flags)


def audit(root, rows):
    index = json.loads((root / "index.json").read_bytes())
    mapping = json.loads((root / "mapping.json").read_bytes())
    pending = {}
    results = {}
    for i, row in enumerate(rows):
        try:
            key = integer(row["document_id"]), integer(row["page_id"])
            pending.setdefault(key, []).append(i)
        except (TypeError, KeyError, ValueError):
            results[i] = ["invalid_identity"]
    counts = Counter()
    for book, entry in index.items():
        manifest = json.loads(load(root, entry["candidate"]))
        if manifest["book"] != book:
            raise ValueError("Wrong book")
        for number, pointer in manifest["pages"].items():
            if not pointer["key"].startswith("offline/"):
                continue
            changes = mapping[f"{book}/{number}"]
            page = json.loads(gzip.decompress(load(root, pointer)))
            for doc in page["documents"].values():
                identity = doc["document_id"], doc["pages"][0]["id"]
                for i in pending.pop(identity, []):
                    try:
                        flags = inspect_row(rows[i], page, changes)
                    except (
                        KeyError,
                        TypeError,
                        IndexError,
                        ValueError,
                        AttributeError,
                    ):
                        flags = ["invalid_snapshot"]
                    if flags:
                        results[i] = flags
                    else:
                        counts["unchanged"] += 1
    counts["unmatched"] = sum(map(len, pending.values()))
    counts["review"] = len(results)
    return {"rows": len(rows), "counts": dict(counts), "review_by_offset": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    rows = json.loads(args.snapshot.read_bytes())
    if not isinstance(rows, list):
        parser.error("Expected a JSON array")
    result = audit(args.candidate, rows)
    print(json.dumps(result, indent=2))
    raise SystemExit(
        int(not rows or result["counts"]["review"] or result["counts"]["unmatched"])
    )
