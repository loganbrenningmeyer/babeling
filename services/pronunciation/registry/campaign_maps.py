"""Draft alternative reader ownership, never write live rules, text or audio."""

from collections import defaultdict
from itertools import pairwise

from campaign_packets import OUT, ROOT, lines  # isort: skip
import sentence_queue as q
from repair_first import prompt


def combine(members):
    group = ""
    owned = []
    for m in members:
        if owned:
            last = owned[-1]
            book, page, lang, par = last["location"]
            if last["location"][:3] == m["location"][:3]:
                assert m["location"][3] in (par, par + 1)
                assert last["tokens"][1] == m["tokens"][0]
            else:
                assert tuple(m["location"]) == (book, page + 1, lang, 0)
                assert last["page_end"] and m["tokens"][0] == 0
            group += " "
        start = len(group)
        assert m["text"].strip()
        group += m["text"]
        owned.append(dict(m, group_chars=[start, len(group)]))
    assert all(group[slice(*r["group_chars"])] == r["text"] for r in owned)
    return {"text": group, "members": owned}


def revise(doc, row, paras, selected, repairs):
    i = row["index"]
    loc = tuple(doc["loc"])
    lo, hi = doc["tokens"]
    v = row["voice"]

    def member(location, a, b):
        raw, ch, _, ofs = paras[location]
        start = ch[0][2]
        assert start <= a < b <= ch[-1][3]
        c, d = ofs[a - start], ofs[b - start]
        return {
            "location": location,
            "page_end": b == ch[-1][3]
            and (*location[:3], location[3] + 1) not in paras,
            "source_sha": q.digest(raw.encode()),
            "tokens": [a, b],
            "chars": [c, d],
            "text": prompt(raw[c:d], location[2]),
            "units": [u for _, u, s, e in ch if s < b and e > a and u],
        }

    def neighbor(before):
        where = loc
        while True:
            edge = lo if before else hi
            if where[1] != loc[1]:
                edge = 0
            options = [
                s for s in selected[(*where, v)] if s["tokens"][int(before)] == edge
            ]
            if options:
                (y,) = options
                m = member(where, *y["tokens"])
                assert m["text"] == y["text"]
                m.update(prior_take=y.get("take"), state=y["state"])
                return m
            assert where == loc
            where = (*loc[:3], loc[3] + (-1 if before else 1))
            if where not in paras:
                assert not before
                where = (loc[0], loc[1] + 1, loc[2], 0)

    parts = row["parts"]
    changes = []
    if i in (155, 156, 188, 189, 196, 244, 412):
        source = doc["text"]
        if i == 189:
            assert (
                loc == ("lazarillo", 35, "es", 3)
                and source.startswith("êbase ")
                and doc["source"].startswith("êbase ")
            )
            text = "Íbase" + source[5:]
            why = "unconfirmed_spelling"
        elif i in (155, 156):
            assert source.count("[16]") == 1 and "[16]" in doc["source"]
            text = source.replace(" [16]", "")
            why = "footnote"
        elif i in (188, 244):
            assert source.startswith("” ") and doc["left"].endswith(".")
            text = source[2:]
            why = "printed_closer"
        else:
            if i == 196:
                assert source.endswith(": „") and doc["right"].startswith("„")
            else:
                assert source.endswith("“ “") and doc["source"].rstrip().endswith("»")
            text = source[:-2]
            why = "duplicate_quote"
        assert text != source and source == doc["printed"]
        m = member(loc, lo, hi)
        m.update(printed=source, text=text)
        if i == 189:
            assert member(loc, lo, lo + 1)["text"] == "êbase"
            m["word_proposal"] = {
                "tokens": [lo, lo + 1],
                "printed": "êbase",
                "spoken": "Íbase",
                "requires": "source confirmation and word receipt",
            }
        elif i in (155, 156):
            raw, ch, _, ofs = paras[loc]
            start = raw.index("[16]", doc["chars"][0], doc["chars"][1])
            tokens = [
                ch[0][2] + n
                for n, (a, b) in enumerate(pairwise(ofs))
                if a < start + 4 and b > start
            ]
            assert member(loc, tokens[0], tokens[-1] + 1)["text"] == "[16]"
            m["silent_proposal"] = [tokens[0], tokens[-1] + 1]
        else:
            token = lo if i in (188, 244) else hi - 1
            assert member(loc, token, token + 1)["text"] in ("”", "„", "“")
            m["silent_proposal"] = [token, token + 1]
        changes.append((why, [m]))
    elif row["reason"] == "paired_edge" or i == 272:
        if not parts:
            return []
        if 351 <= i <= 355:
            (repair,) = [
                r
                for r in repairs
                if r["reason"] != "letter_closing"
                and tuple(r["parts"][0]["location"]) == loc
            ]
            members = [
                member(tuple(p["location"]), *p["tokens"]) for p in repair["parts"]
            ]
            assert all(
                m["source_sha"] == p["source_sha"] and m["text"] == p["display"].strip()
                for m, p in zip(members, repair["parts"], strict=True)
            )
            assert combine(members)["text"] == repair["text"]
            assert members[0]["tokens"][1] == hi
            changes.append(
                ("retain_prior_split", [member(loc, lo, members[0]["tokens"][0])])
            )
            changes.append(("pinned_prose_join", members))
        elif i in (233, 234, 235, 236, 237, 266, 267, 268, 269):
            nxt = neighbor(False)
            if i in (267, 268, 269):
                raw, ch, _, ofs = paras[nxt["location"]]
                end = nxt["chars"][0] + nxt["text"].index("!...") + 4
                while end < len(raw) and raw[end].isspace():
                    end += 1
                assert end in ofs
                nxt = member(
                    nxt["location"], nxt["tokens"][0], ch[0][2] + ofs.index(end)
                )
            changes.append(("continuation", [member(loc, lo, hi), nxt]))
        else:
            prev = neighbor(True)
            changes.append(("continuation", [prev, member(loc, *parts[0]["tokens"])]))
            changes.extend(("separate", [member(loc, *p["tokens"])]) for p in parts[1:])
    elif row["reason"] == "split_mapping":
        changes.extend(("separate", [member(loc, *p["tokens"])]) for p in parts)
    drafts = []
    for action, members in changes:
        candidate = combine(members)
        candidate.update(action=action, id=q.identity(loc[2], v, candidate["text"]))
        drafts.append(candidate)
    if drafts:
        all_parts = [m for draft in drafts for m in draft["members"]]
        combine(all_parts)
        local = [x for x in all_parts if x["location"] == loc]
        assert local[0]["tokens"][0] <= lo and local[-1]["tokens"][1] >= hi
    return drafts


def prepare_maps(docs, ledger, paras, selected, original, sentence, speeds, rates):
    repairs = list(lines(ROOT / "phase-a5-5/source-repairs.jsonl"))
    claims = defaultdict(list)
    needed = {tuple(x["loc"][:3]) for x in docs}
    needed |= {(b, p + 1, l) for b, p, l in needed}
    for tag, *fields in lines(OUT / "current.jsonl"):
        if tag == "row" and tuple(fields[:3]) in needed:
            selected[tuple(fields[:5])] = fields[-1]
    for r in ledger:
        x = docs[r["index"]]
        v = r["voice"]
        lang = x["loc"][2]
        r["alternatives"] = revise(x, r, paras, selected, repairs)
        for draft in r["alternatives"]:
            text = draft["text"]
            ref = original.get((v, lang, text))
            draft["matching_original"] = ref
            draft["existing_sentence"] = sentence.get(draft["id"])
            n = len(text)
            draft["estimate_s"] = max(rates[v], speeds[v]) * n
            draft["policy_hold"] = q.hold(
                {
                    "text": text,
                    "characters": n,
                    "estimated_seconds": draft["estimate_s"],
                    "voice": v,
                    "lane": "first_batch",
                    "flags": [],
                },
                speeds,
                True,
            )
            draft["launchable"] = False
            draft["reference"] = r["reference"]
            for m in draft["members"]:
                claims[(*m["location"][:3], v)].append((*m["tokens"], r["id"]))
    for spans in claims.values():
        for a, b in pairwise(sorted(spans)):
            assert a[1] <= b[0], (a, b)
