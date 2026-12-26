"""Offline Arabic passage triage. Never commit a replacement to an audio queue."""

import itertools
import re
from difflib import SequenceMatcher

from arabic_audit import edits, normalize


def screen(text, heard, corroboration, paired):
    """Check an unprompted transcript against text, second decoder and peer narrator."""
    target, transcript, other, peer = map(
        normalize, (text, heard, corroboration, paired)
    )
    if not target or not transcript or not other:
        return "review", "missing transcript"
    if any(c.isdigit() for c in target + transcript + other):
        return "review", "number formatting"
    words = [normalize(w) for w in text.split() if normalize(w)]
    if not words:
        return "review", "no words"
    tokens = [normalize(w) for w in heard.split() if normalize(w)]
    other_tokens = [normalize(w) for w in corroboration.split() if normalize(w)]
    for i in range(len(tokens) - 1):
        token = tokens[i]
        if (
            len(token) < 2
            or token != tokens[i + 1]
            or token not in words
            or token * 2 in target
        ):
            continue
        same = any(a == b == token for a, b in itertools.pairwise(other_tokens))
        opening = (
            i == 0 and not other.startswith(words[0]) and peer.startswith(words[0])
        )
        if same or opening:
            return "retry", "unexpected repetition"
    for op, a, b, c, d in SequenceMatcher(
        None, target, transcript, autojunk=False
    ).get_opcodes():
        chunk = target[a:b]
        if (
            op in ("delete", "replace")
            and len(chunk) >= 3
            and len(chunk) > (d - c)
            and chunk in peer
            and chunk not in other
            and chunk not in transcript
        ):
            return "retry", "missing text"
        if (
            op == "insert"
            and a == len(target)
            and len(transcript[c:d]) == 1
            and transcript[-1] not in "اوهةين"
            and other.endswith(transcript[-1])
            and target[-1] != transcript[-1]
        ):
            return "retry", "extra final consonant"
    for decoded in (transcript, other):
        # An ASR decoder may collapse an entire repeated phrase.
        for match in re.finditer(r"(.{6,}?)\1", decoded):
            if match[0] not in target:
                return "review", "possible phrase repetition"
    if len(target) <= 6 and target not in (transcript, other):
        return "review", "short passage disagreement"
    if edits(target, transcript) >= max(3, 0.18 * len(target)):
        return "review", "high transcript error"
    return "keep", ""


def recommend(text, reason, baseline, candidates, peer):
    """Prefer the original unless a signal-safe take improves agreement without a regression."""
    target = normalize(text)

    def scores(pair):
        return tuple(edits(target, normalize(t)) for t in pair)

    old = scores(baseline)
    approved = []
    for key, pair, signal_ok in candidates:
        if not signal_ok or screen(text, *pair, peer)[0] != "keep":
            continue
        a, b = scores(pair)
        if a >= old[0] or b > old[1]:
            continue
        if reason == "extra final consonant" and not all(
            normalize(t).endswith(normalize(text.split()[-1])) for t in pair
        ):
            continue
        if reason == "unexpected repetition" and not all(
            normalize(t).startswith(normalize(text.split()[0])) for t in pair
        ):
            continue
        if reason == "missing text":
            missing = [
                target[u:v]
                for tag, u, v, _, _ in SequenceMatcher(
                    None, target, normalize(baseline[0]), autojunk=False
                ).get_opcodes()
                if tag != "equal" and v - u >= 3
            ]
            if any(part not in normalize(t) for t in pair for part in missing):
                continue
        approved.append((a + b, a, key))
    return min(approved)[-1] if approved else None


def triage(records, small, base):
    """Pair passages by unit. Never infer an isolated word's quality from ASR."""
    by_unit = {}
    for row in records:
        if row["state"] == "accepted" and row["kind"] == "passage":
            by_unit.setdefault(row["unit"], []).append(row)
    result = []
    for group in by_unit.values():
        for row in group:
            h = row["sha"]
            a = small.get(h, [""])[0]
            b = base.get(h, [""])[0]
            peer = next(
                (
                    small.get(x["sha"], [""])[0]
                    for x in group
                    if x["voice"] != row["voice"]
                ),
                "",
            )
            text = row.get("spoken") or row["text"]
            action, reason = (
                screen(text, a, b, peer) if peer else ("review", "missing peer")
            )
            if str(row.get("loop")) == "True":
                action, reason = "review", "repeated waveform"
            result.append(
                {
                    "id": int(row["id"]),
                    "voice": row["voice"],
                    "unit": int(row["unit"]),
                    "sha": h,
                    "text": text,
                    "action": action,
                    "reason": reason,
                    "peer": peer,
                    "baseline": [a, b],
                    "span": int(row["span_ms"]),
                }
            )
    return result
