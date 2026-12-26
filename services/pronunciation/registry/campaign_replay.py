"""Audio First only. Replay one pinned set of occurrence decisions in a disposable queue."""

import re
from collections import Counter, defaultdict
from contextlib import closing
from itertools import pairwise
from pathlib import Path

from campaign_packets import BASE, OUT, ROOT, encode, signature, rows, lines, extract  # isort: skip
import sentence_queue as q
from repair_first import prompt

# Snapshot-specific answers are local artifacts, never defaults for new passages.
PACKETS = "032adef692d3c12f80f9e1027e3fe901c4d5a8b54ff3cf51c3388e6ac7d47f81"
VOTES = "9a24e4951012e6c706af3f45131c0f5a8219fc7cc31b7b19d7e636b1fb5adb4b"


def checked_votes(packets, answers):
    expected = {}
    for x in packets:
        assert signature({k: v for k, v in x.items() if k != "key"}) == x["key"]
        t = x["text"]
        marks = [
            m.end()
            for m in re.finditer(r"[.!?…]+", t)
            if re.search(r"\w", t[m.end() :])
        ]
        for kind, pos in [
            ("left", 0),
            *(("internal", n) for n in marks),
            ("right", len(t)),
        ]:
            k = signature([x["key"], kind, pos])
            assert k not in expected
            expected[k] = (x["key"], kind, pos)
    result = defaultdict(list)
    for r in answers:
        key, kind, pos = expected.pop(r["point"])
        assert (key, kind, pos) == (r["packet"], r["kind"], r["position"])
        assert r["label"] in (set("SKU") if kind == "internal" else set("PJU"))
        result[key].append((pos, kind, r["label"]))
    assert not expected
    return result


def spans(x, points, para):
    """Return half-open token spans only where all cuts map exactly onto token edges."""
    raw, ch, _, offs = para
    base = ch[0][2]
    i, j = x["tokens"]
    a, b = x["chars"]
    assert [offs[i - base], offs[j - base]] == [a, b] and q.digest(raw.encode()) == x[
        "source_sha"
    ]
    lang = x["loc"][2]
    assert prompt(raw[a:b], lang) == x["printed"]
    cuts = [i]
    for n, _, code in sorted(points):
        if code != "S":
            continue
        if x["printed"] != x["text"] or "&" in raw[a:b]:
            return []
        start = a + len(raw[a:b]) - len(raw[a:b].lstrip()) + n
        # Only move a closing glyph left if separated from the next word.
        m = re.match(r"""(?:[’”"»«“‘)\]]+)?\s+""", raw[start:b])
        if not m:
            return []
        edge = start + m.end()
        if edge not in offs:
            return []
        token = base + offs.index(edge)
        if not cuts[-1] < token < j:
            return []
        cuts.append(token)
    cuts.append(j)
    parts = []
    for lo, hi in pairwise(cuts):
        c, d = offs[lo - base], offs[hi - base]
        text = prompt(raw[c:d], lang)
        if not re.search(r"\w", text):
            return []
        if len(cuts) == 2:
            text = x["text"]
        parts.append(
            {
                "tokens": [lo, hi],
                "chars": [c, d],
                "text": text,
                "units": [u for _, u, s, e in ch if s < hi and e > lo and u],
            }
        )
    assert "".join(raw[s["chars"][0] : s["chars"][1]] for s in parts) == raw[a:b]
    return parts


def connected_hold(members, allowed):
    return any(m not in allowed for m in members)


def safe_scope(proof, rec):
    return (
        proof["isolated"] == "True"
        and proof["audio_verified"] == "True"
        and proof["exact_edges"] == "True"
        and not rec["occurrences"]
    )


def apply(out, records, report, results, receipts, selected, blocks, speeds, sandbox):
    assert q.digest((OUT / "packets.jsonl").read_bytes()) == PACKETS
    assert q.digest((OUT / "votes.jsonl").read_bytes()) == VOTES
    docs = extract()
    assert encode(docs) == encode(list(lines(OUT / "packets.jsonl")))
    votes = checked_votes(docs, lines(OUT / "votes.jsonl"))
    old = {x["id"]: x for x in lines(BASE / "combined.jsonl")}
    assert len(old) == 7328
    assert set(old).isdisjoint(v["id"] for x in docs for v in x["voices"])
    assert all(records[k] == r for k, r in old.items())
    facts = {r["id"]: r for r in rows(BASE / "context.csv")}
    paras = {tuple(x[:4]): x[4:] for x in lines(ROOT / "split-audit/verified.jsonl")}
    quarantine = {
        int(r["job"]): r for r in rows(Path(__file__).with_name("quarantine.csv"))
    }
    sentence = {
        k: (state, j, h)
        for k, state, j, h in sandbox.execute(
            "select candidate,state,id,sha from sentences join jobs on job=id"
        )
    }
    with closing(q.readonly(ROOT)) as db:
        original = {
            (v, l, t): (j, u, h)
            for v, l, t, j, u, h in db.execute(
                "select voice,lang,text,j.id,u.id,sha from jobs j join units u on j.unit=u.id where j.kind='passage' and state='accepted'"
            )
        }
    proposed = defaultdict(list)
    ledger = []
    for index, x in enumerate(docs):
        loc = tuple(x["loc"])
        lang = loc[2]
        a, b = x["tokens"]
        points = votes[x["key"]]
        codes = {p[2] for p in points}
        parts = spans(x, points, paras[loc])
        for item in x["voices"]:
            k = item["id"]
            v = item["voice"]
            r = records[k]
            proof = facts.get(k, {})
            assert r["text"] == x["text"] and r["voice"] == v
            assert k not in sentence and (v, lang, r["text"]) not in original
            units = list(map(int, item["units"].split()))
            jobs = list(map(int, item["jobs"].split()))
            takes = []
            for u, j in zip(units, jobs, strict=True):
                unit, voice, state, n, h = receipts[j]
                assert (unit, voice) == (u, v)
                takes.append([j, state, n, h])
            siblings = selected[(*loc, v)]
            (owner,) = [y for y in siblings if y["tokens"] == [a, b]]
            assert owner["text"] == r["text"]
            assert all(l["tokens"][1] == h["tokens"][0] for l, h in pairwise(siblings))
            footprint = set(units)
            ch = paras[loc][1]
            linked = []
            # Propagate alternating reader span -> recording unit links to closure.
            while True:
                size = len(footprint)
                linked = []
                for y in siblings:
                    i, j = y["tokens"]
                    touched = {u for _, u, s, e in ch if s < j and e > i and u}
                    if touched & footprint:
                        footprint.update(touched)
                        linked.append(y)
                if len(footprint) == size:
                    break
            atom = [linked[0]["tokens"][0], linked[-1]["tokens"][1]]
            neighbors = [
                {
                    "tokens": y["tokens"],
                    "state": y["state"],
                    "take": y.get("take"),
                    "text": y["text"],
                }
                for y in linked
                if y != owner
            ]
            draft = []
            for p in parts:
                pk = q.identity(lang, v, p["text"])
                match = original.get((v, lang, p["text"]))
                draft.append(
                    dict(
                        **p,
                        id=pk,
                        existing_sentence=sentence.get(pk),
                        matching_original=match,
                        same_unit=bool(match and [match[1]] == p["units"]),
                        publish=False,
                    )
                )
            route = item["route"]
            reason = "whole"
            if "U" in codes:
                reason = "ambiguous"
            elif re.search(r"\[\d+\]", r["text"]):
                reason = "footnote"
            elif "J" in codes:
                reason = "paired_edge"
            elif "S" in codes:
                reason = "split_mapping" if parts else "split_token_review"
            elif route == "length":
                reason = "length"
            elif "initials" in report[k]["flags"]:
                reason = "initials"
            elif any(
                j in quarantine or n >= 2 or state != "accepted" or not h
                for j, state, n, h in takes
            ):
                reason = "receipt"
            elif route == "source_review":
                if (
                    proof["verified_spacing"] == "True"
                    and proof["decision"] == "internal_punctuation"
                    and not neighbors
                ):
                    reason = "whole"
                elif (
                    x["reason"] == ["receipt_exception"] or "receipt" in x["reason"][0]
                ):
                    reason = "receipt"
                elif neighbors:
                    reason = "shared_ownership"
                elif not safe_scope(proof, r):
                    reason = "source_mapping"
                elif index in (212, 213):
                    if not all(
                        t.count("{") == t.count("}") == 1
                        and t.index("{") < t.index("}")
                        for t in (x["source"], x["text"])
                    ):
                        reason = "ambiguous"
                elif index not in (270, 271, 393):
                    reason = "source_mapping"
            elif proof.get("exact_edges") != "True":
                reason = "source_mapping"
            if reason == "whole":
                assert (
                    parts
                    and len(parts) == 1
                    and parts[0]["units"] == units
                    and proof["audio_verified"] == "True"
                )
                if r["occurrences"]:
                    (oc,) = [
                        y
                        for y in r["occurrences"]
                        if tuple(y["location"]) == loc and y["tokens"] == [a, b]
                    ]
                    assert (
                        oc["source_sha"] == x["source_sha"] and oc["receipts"] == takes
                    )
                    if neighbors and (not item["block"] or oc["atomic_tokens"] != atom):
                        reason = "shared_ownership"
                else:
                    assert not neighbors and safe_scope(proof, r)
                    oc = {
                        "location": list(loc),
                        "tokens": [a, b],
                        "units": units,
                        "source_sha": x["source_sha"],
                        "scope": "isolated_source_review",
                        "atomic_tokens": None,
                        "block": None,
                        "receipts": takes,
                    }
                if reason == "whole":
                    proposed[k].append(oc)
            ledger.append(
                {
                    "packet": x["key"],
                    "index": index,
                    "id": k,
                    "voice": v,
                    "reference": r["reference"],
                    "location": loc,
                    "tokens": [a, b],
                    "prior": route,
                    "reason": reason,
                    "source_sha": x["source_sha"],
                    "prior_takes": takes,
                    "old_text": r["text"],
                    "parts": draft,
                    "neighbors": neighbors,
                    "ownership": atom,
                    "block": item["block"],
                    "publish": False,
                }
            )
    counts = Counter(d["id"] for d in ledger)
    assert set(counts) == set(report) - set(old)
    for k, occ in proposed.items():
        if len(occ) != counts[k]:
            continue
        r = records[k]
        proposal = dict(
            r, occurrences=occ, flags=[s for s in r["flags"] if s != "boundary_check"]
        )
        q.validate(proposal)
        assert not q.hold(proposal, speeds, True)
        records[k] = proposal
        report[k]["route"] = (
            "shared" if "shared_block" in proposal["flags"] else "standalone"
        )
        results[k]["reason"] = "context_verified"
    from campaign_maps import prepare_maps

    with closing(q.readonly(ROOT)) as db:
        rates = {
            v: s / c
            for v, s, c in db.execute(
                "select voice,sum(seconds),sum(length(text)) from jobs j join units u on j.unit=u.id where j.kind='passage' and state='accepted' and length(text)>=100 group by voice"
            )
        }
    prepare_maps(docs, ledger, paras, selected, original, sentence, speeds, rates)
    return ledger, old


def finish(out, review, blocks, write):
    ledger, old = review
    plan = {x["id"]: x for x in lines(out / "combined.jsonl")}
    assert all(plan[k] == r for k, r in old.items())
    for members in blocks.values():
        if set(plan) & members:
            assert not connected_hold(members, plan)
    additions = set(plan) - set(old)
    assert additions <= {x["id"] for x in ledger if x["reason"] == "whole"}
    for x in ledger:
        x["eligible"] = x["id"] in additions
        if not x["eligible"] and x["reason"] == "whole":
            x["reason"] = "blocked_dependency"
        x["blocking_ids"] = sorted(
            set().union(*(g - plan.keys() for g in blocks.values() if x["id"] in g))
        )
    (out / "ledger.jsonl").write_text("".join(encode(x) + "\n" for x in ledger))
    write(
        "delta",
        [
            {
                k: r[k]
                for k in (
                    "index",
                    "id",
                    "voice",
                    "prior",
                    "reason",
                    "eligible",
                    "old_text",
                    "packet",
                )
            }
            for r in ledger
        ],
    )
    stats = Counter(x["reason"] for x in ledger)
    assert len(plan) == len(old) + len(additions) and len(ledger) == 1143
    write(
        "newly_eligible",
        [
            {
                "id": k,
                "voice": plan[k]["voice"],
                "language": plan[k]["lang"],
                "text": plan[k]["text"],
                "route": next(x["prior"] for x in ledger if x["id"] == k),
            }
            for k in sorted(additions)
        ],
    )
    write(
        "mapping_proposals",
        [
            {
                "index": r["index"],
                "old_id": r["id"],
                "new_id": d["id"],
                "voice": r["voice"],
                "action": d["action"],
                "policy_hold": d["policy_hold"],
                "launchable": False,
                "old_text": r["old_text"],
                "new_text": d["text"],
                "members": encode(d["members"]),
            }
            for r in ledger
            for d in r["alternatives"]
        ],
    )
    print(stats)
