"""Punctuation checks on aligned sentence slots, preserving their boundaries."""
import re


BRACKETS = {"]": "[", ")": "(", "}": "{", "）": "（", "】": "【", "］": "［"}


def punctuation_patch(source, target, tgt):
    result = list(target)
    for i, (left, line) in enumerate(zip(source, target, strict=True)):
        if left.rstrip().endswith(":") and line.rstrip().endswith(":."):
            result[i] = line.rstrip()[:-1]
    for i in range(1, len(source)):
        close = source[i].strip()
        if close not in BRACKETS:
            continue
        duplicate = result[i].strip() == result[i-1].strip()
        if not duplicate and target[i].strip() != close:
            continue
        opening = BRACKETS[close]
        if (source[i-1].count(opening) == source[i-1].count(close)+1
                and result[i-1].count(opening) == result[i-1].count(close)
                and opening in result[i-1] and result[i-1].rstrip().endswith(close)):
            result[i-1] = result[i-1].rstrip()[:-1].rstrip()
            result[i] = close
    if tgt == "es":
        # Only a complete, single utterance with a clear start. Inverted
        # punctuation can legitimately begin midway through a larger sentence.
        for i in range(len(result)-1):
            mark = result[i].rstrip()[-1:]
            if (mark in ("¡", "¿") and result[i].rstrip()[:-1].rstrip().endswith((".", "!", "?"))
                    and result[i+1].lstrip().startswith(mark) and not source[i].rstrip().endswith(mark)):
                result[i] = result[i].rstrip()[:-1].rstrip()
        depth = {"?": 0, "!": 0}
        for i, (left, line) in enumerate(zip(source, result)):
            entering = depth.copy()
            for ch in line:
                if ch in "¿¡":
                    depth[{"¿": "?", "¡": "!"}[ch]] += 1
                elif ch in "?!":
                    depth[ch] = max(0, depth[ch]-1)
            match = re.fullmatch(r'([\s«“"—–]*)([^¿¡!?;:.…]+)([!?])([»”"\s]*)', line)
            if not match or not left.rstrip('”»’" 」』').translate(str.maketrans("？؟！", "??!")).endswith(match[3]):
                continue
            if entering[match[3]]:
                continue
            if "," in match[2] or not match[2][:1].isupper():
                continue
            result[i] = match[1] + {"?": "¿", "!": "¡"}[match[3]] + line[len(match[1]):]
    return {i: text for i, text in enumerate(result) if text != target[i]}


def page_punctuation(request, edition, tgt):
    for p, q in zip(request.paragraphs, edition.paragraphs, strict=True):
        patch = punctuation_patch([s.source for s in p.sentences], [s.target for s in q.sentences], tgt)
        for i, text in patch.items():
            yield p.par_id, q.sentences[i], text
