"""Arabic dictionary keys only. Never split or rewrite reader tokens."""

import re

MARKS = re.compile("[ـً-ْٰ]")


def keys(word):
    yield word
    bare = MARKS.sub("", word)
    if word != bare:
        yield bare
    if " " not in bare and bare.startswith("ال") and len(bare) >= 5:
        yield bare[2:]


def stems(word):
    """Bounded hypotheses only. The ranker requires aligned gloss support."""
    bare = MARKS.sub("", word)
    if not re.fullmatch("[ء-غف-ي]{3,}", bare):
        return
    prefixes = [bare]
    if len(bare) >= 4 and bare[0] in "وفلب":
        prefixes.append(bare[1:])
        yield bare[1:]
        if bare[1:].startswith("ال") and len(bare) >= 6:
            yield bare[3:]
    for form in prefixes:
        for suffix in ("ها", "هم", "هن", "نا", "ني", "كم", "ه", "ك", "ي"):
            if form.endswith(suffix) and len(form) >= len(suffix) + 2:
                yield form[: -len(suffix)]
                break
