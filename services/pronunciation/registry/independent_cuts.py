"""Evaluate each selected take independently on a single master timeline."""

from collections import defaultdict

import process_selection as p


def checked_cut(row, item, ref, text, clip):
    # Keep both local edge checks auditable even when the adjacent clip failed
    # its far edge. p.clip_for also screens the words and the decoded AAC.
    span = p.locate(text, item["text"])
    p.require(span, "ambiguous_text")
    x, y, _, marks, _ = p.timeline(ref, row["location"][2], text, p.MFA)
    evidence = p.measure(x, marks, span)
    p.require("hold" not in evidence, evidence.get("hold", "invalid_timeline"))
    edges = []
    for k in span:
        if k in (0, len(marks)):
            edges.append({"sample": 0 if k == 0 else len(y), "end_of_master": True})
        else:
            edge = evidence["edges"][str(k)]
            p.require("hold" not in edge, edge.get("hold", "missing_edge"))
            edges.append(edge)
    p.require([e["sample"] for e in edges] == clip["bounds"], "edge_drift")
    return dict(clip, checked_edges=edges)


def aligned_items(row, failures=None):
    if failures is None:
        failures = {}
    groups = defaultdict(list)
    sentences = row["sentences"]
    for i, item in enumerate([*sentences, row["paragraph"]]):
        ref = p.candidate(item)
        if ref:
            groups[ref].append((i, item))
    selected = {}
    for ref, members in groups.items():
        text = p.texts[ref]
        record = p.provider.get(ref[2], row["voice"], text)
        if not record or not record[0]:
            for i, _ in members:
                failures[i] = (
                    "mfa_" + record[1].rsplit(":", 1)[-1]
                    if record
                    else "mfa_unavailable"
                )
            continue
        cuts = []
        for i, item in members:
            trial = dict(item, timeline=p.MFA, alignment_key=p.catalog.key(*record))
            trial.pop("processed_range", None)
            trial.pop("word_starts", None)
            try:
                clip = p.clip_for(row, trial, False)
                if clip["bounds"]:
                    clip = checked_cut(row, trial, ref, text, clip)
                    if i < len(sentences):
                        cuts.append((i, clip["bounds"]))
                selected[i] = clip
            except ValueError as exc:
                failures[i] = str(exc)
        # A disputed join affects only its participants. Nonadjacent cuts
        # separated by a hold can have a gap, but may never overlap.
        for pos, (i, (_, end)) in enumerate(cuts):
            for j, (start, _) in cuts[pos + 1 :]:
                if end > start or (j == i + 1 and end != start):
                    for index in (i, j):
                        failures[index] = "mfa_neighbor"
                        selected.pop(index, None)
    return selected
