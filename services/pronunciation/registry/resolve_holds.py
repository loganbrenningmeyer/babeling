"""Conservative generation-only checks. Never rewrite the spoken input."""

import csv
import json
import re

# A title followed by a capitalized name is internal to the frozen sentence.
TITLES = {
    "en": {"Mr", "Mrs", "Dr", "Ms"},
    "fr": {"M", "Mme", "Mlle", "Dr"},
    "de": {"Dr", "Mr", "Mrs"},
    "es": {"Sr", "Sra", "Dr", "Dra", "Mr", "Mrs"},
    "it": {"Sig", "Dott", "Mr", "Mrs"},
}


def boundary(text, lang, dialogue=False):
    body = text.strip().lstrip('—–-«“‘"¿¡( „‚»‹').rstrip('”’"»)]} “‘«›')
    if not body[:1].isupper():
        return False, "noncapital_start"
    if dialogue and body.endswith(":"):
        body = body[:-1] + "."
    if not body.endswith((".", "!", "?")):
        return False, "nonterminal_end"
    if re.search(r"\.{2}|…", body):
        return False, "ellipsis"
    titles = []
    for match in re.finditer(r"[.!?]", body[:-1]):
        i = match.start()
        if (
            lang in ("es", "de", "it")
            and body[i] == "."
            and body[i - 1 : i].isdigit()
            and body[i + 1].isdigit()
        ):
            continue
        if body[i] == ".":
            if re.search(r"(?<![\w.])St$", body[:i]) and re.match(
                r"\s+(Simon|Clair|George)\b", body[i + 1 :]
            ):
                titles.append("saint")
                continue
            if (
                lang == "de"
                and re.search(r"(?<![\w.])(?:[1-9]|[12]\d|3[01])$", body[:i])
                and re.match(
                    r"\s+(Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\b",
                    body[i + 1 :],
                )
            ):
                titles.append("date")
                continue
            if (
                lang == "en"
                and re.search(r"\bNo$", body[:i])
                and re.match(r"\s+\d+\b", body[i + 1 :])
            ):
                titles.append("number")
                continue
        title = re.search(r"(?<![\w.])([A-Za-z]+)$", body[:i])
        following = re.match(r"\s+([^\W\d_]+)", body[i + 1 :])
        if not (
            body[i] == "."
            and title
            and title[1] in TITLES.get(lang, set())
            and following
            and following[1][0].isupper()
            and len(following[1]) > 1
        ):
            return False, "internal_punctuation"
        titles.append(title[1])
    if dialogue:
        return True, "dialogue_intro"
    for item in ("saint", "date", "number"):
        if item in titles:
            return True, item
    return True, "title" if titles else "typography"


def read_csv(path):
    with path.open() as f:
        yield from csv.DictReader(f)


def resolve(audit, base, report, records, groups, key, q, speeds, sandbox):
    before = {x["id"]: x for x in read_csv(audit / "combined/candidates.csv")}
    assert before.keys() == report.keys()
    pending = {
        x[0]
        for x in sandbox.execute("select candidate from sentences where selected=1")
    }
    held = {
        k
        for k, x in before.items()
        if x["route"] in ("source_review", "dependent", "length", "boundary")
    }
    assert pending == before.keys() - held
    reader = {
        (*key(x), x["voice"], x["text"])
        for x in read_csv(audit / "original-reader-splits.csv")
        if x["corrected_boundary"] == "True"
    }
    changed = {
        (x["book"], int(x["page"]), x["language"], int(x["start"]), int(x["end"]))
        for x in read_csv(audit / "boundary-changes.csv")
    }
    with (base / "holds.jsonl").open() as f:
        reasons = {tuple(x["location"]): x["reasons"] for x in map(json.loads, f)}
    with (q.default / "split-audit/verified.jsonl").open() as f:
        paragraphs = {tuple(x[:4]): x[4].strip() for x in map(json.loads, f)}

    def dialogue_intro(x):
        b, p, l, i = key(x)[:4]
        return (
            x["text"].endswith(":")
            and paragraphs[b, p, l, i].endswith(x["text"])
            and paragraphs.get((b, p, l, i + 1), "").startswith(
                ("—", "«", '"', "“", "„", "»")
            )
        )

    result = {}
    for cid in sorted(held):
        r, rec, items = report[cid], records[cid], groups[cid]
        route = before[cid]["route"]
        assert r["text"] == before[cid]["text"] and r["voice"] == before[cid]["voice"]
        exact = all(
            (*key(x), x["voice"], x["text"]) in reader
            and key(x)[:3] + key(x)[4:] not in changed
            for x in items
        )
        ok, reason = boundary(
            r["text"], r["language"], all(dialogue_intro(x) for x in items)
        )
        if route == "length":
            reason = "over_713_chars" if r["chars"] > 713 else "over_46_seconds"
        elif route == "source_review":
            reason = (
                " ".join(
                    sorted({s for x in items for s in reasons.get(key(x)[:4], [])})
                )
                or r["flags"]
            )
        elif route == "dependent":
            reason = "shared_block"
        elif "initials" in r["flags"]:
            reason = "initials"
        elif ok and not exact:
            reason = "reader_span_mismatch"
        elif ok:
            assert r["route"] == "boundary" and "boundary_check" in rec["flags"]
            proposal = dict(
                rec, flags=[f for f in rec["flags"] if f != "boundary_check"]
            )
            q.validate(proposal)
            assert not q.hold(proposal, speeds, True)
            records[cid] = proposal
            r["route"] = (
                "shared" if "shared_block" in proposal["flags"] else "standalone"
            )
        result[cid] = {
            "id": cid,
            "prior_route": route,
            "reason": reason,
            "exact_reader": exact,
            "flags": r["flags"],
            "voice": r["voice"],
            "language": r["language"],
            "chars": r["chars"],
            "seconds": r["max_s"],
            "text": r["text"],
        }
    return result


def summarize(out, audit, decisions, uses, write):
    from collections import defaultdict

    def load(path):
        with path.open() as f:
            return {r["id"]: r for r in map(json.loads, f)}

    original = load(audit / "combined/combined.jsonl")
    proposed = load(out / "combined.jsonl")
    assert all(proposed[k] == r for k, r in original.items())
    additions = [x for x in decisions.values() if x["eligible"]]
    assert proposed.keys() - original.keys() == {x["id"] for x in additions}
    corrected = set()
    if out.name == "context":
        prior = load(audit / "resolution/combined.jsonl")
        assert all(proposed[k] == r for k, r in prior.items())
        checks = defaultdict(list)
        for row in read_csv(out / "context.csv"):
            checks[row["id"]].append(row)
        for k in proposed.keys() - prior.keys():
            assert len(checks[k]) == len(proposed[k]["occurrences"])
            assert all(
                row["exact_edges"] == "True"
                and row["decision"].startswith("pass:")
                and row["spoken"] == proposed[k]["text"]
                for row in checks[k]
            )
            corrected.add(k)
        write("newly_eligible", [x for x in additions if x["id"] not in prior])
    assert all(
        (x["exact_reader"] or x["id"] in corrected)
        and proposed[x["id"]]["text"] == x["text"]
        for x in additions
    )
    write("eligible", additions)
    places = defaultdict(set)
    for u in uses:
        places[u["id"]].add(
            f"{u['book']} p{u['page']} par{u['paragraph']} [{u['start']},{u['end']})"
        )
    review = defaultdict(list)
    for x in decisions.values():
        if not x["eligible"]:
            review[x["prior_route"], x["language"], x["text"]].append(x)
    rows = []
    for (route, lang, text), items in sorted(review.items()):
        blocked = {k for x in items for k in x["blocking_ids"].split()}
        rows.append(
            {
                "route": route,
                "language": lang,
                "text": text,
                "prompts": len(items),
                "reasons": " | ".join(sorted({x["reason"] for x in items})),
                "voices": " ".join(sorted(x["voice"] for x in items)),
                "locations": " | ".join(
                    sorted(set.union(*(places[x["id"]] for x in items)))
                ),
                "blocked_by": " | ".join(
                    sorted({decisions[k]["text"] for k in blocked})
                ),
                "ids": " ".join(x["id"] for x in items),
            }
        )
    write("review", rows)
