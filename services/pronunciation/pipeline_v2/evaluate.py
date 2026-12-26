"""Compare the same available rows before and after the B rules, and with V1."""

from collections import Counter

import arabic
import expansion

from .refine import refine


def spans(lang, r):
    if r["legacy_passages"] is None:
        return None
    if lang == "ja":
        return [p["span"] for p in r["narration"]]
    if lang == "ar":
        items = arabic.units(r["evidence"])
    else:
        items = expansion.reviewed_spans(r["text"], r["evidence"] or {})
    result = [[a, b] for kind, a, b, *_ in items if kind == "passage"]
    if len(result) != r["legacy_passages"]:
        raise ValueError("Legacy grouping drift")
    return result


class Comparison:
    def __init__(self, writer):
        self.writer = writer
        self.totals = Counter()
        writer.writerow(
            [
                "location",
                "target_sha",
                "rule",
                "stage1a",
                "stage1b",
                "v1_spans",
                "v2_spans",
                "remaining",
                "target",
            ]
        )

    def apply(self, lang, r):
        legacy = spans(lang, r)
        before = r["status"]
        flagged = any("check_internal_boundary" in u["holds"] for u in r["narration"])
        original = r["narration"]
        rule = refine(lang, r)
        if rule == "sentence_boundaries":
            for key in (
                ("spoken", "alternate", "target") if lang == "ja" else ("spoken",)
            ):
                merged = "".join(part[key] for part in r["narration"])
                if "".join(merged.split()) != "".join(original[0][key].split()):
                    raise ValueError("Changed reading at " + r["location"])
            for part in r["narration"]:
                lo, hi = part["span"]
                if not any(lo <= w["span"][0] < w["span"][1] <= hi for w in r["words"]):
                    raise ValueError("Empty group at " + r["location"])
        after = r["status"]
        field = "reading_span" if lang == "ar" else "span"
        proposed = [p[field] for p in r["narration"]]
        counts = self.totals
        counts[before + "_to_" + after] += 1
        counts["rule_" + rule] += 1
        counts["flagged_before"] += int(flagged)
        counts["flagged_after"] += int(
            any("check_internal_boundary" in u["holds"] for u in r["narration"])
        )
        if legacy is not None:
            if len(legacy) > 1 and len(proposed) == 1:
                counts["consolidated_" + after] += 1
            if lang in ("ko", "pt") and (r["evidence"] or {}).get("break"):
                counts["reviewed_break_rows"] += 1
            elif len(legacy) > 1:
                counts["legacy_multipart_without_reviewed_break"] += 1
            counts["same_input_rows"] += 1
            counts["changed_grouping"] += int(legacy != proposed)
            counts["v1_multipart"] += int(len(legacy) > 1)
            counts["v2_multipart"] += int(len(proposed) > 1)
            counts["multipart_to_single"] += int(len(legacy) > 1 and len(proposed) == 1)
            counts["single_to_multipart"] += int(len(legacy) == 1 and len(proposed) > 1)
        if flagged or legacy is not None and legacy != proposed:
            reasons = set(r["holds"])
            for u in r["narration"] + r["words"]:
                reasons.update(u["holds"])
            self.writer.writerow(
                [
                    r["location"],
                    r["target_sha"],
                    rule,
                    before,
                    after,
                    legacy,
                    proposed,
                    " ".join(sorted(reasons)),
                    r["text"],
                ]
            )
