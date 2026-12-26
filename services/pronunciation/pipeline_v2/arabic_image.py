"""The V2 SILMA policy: V1's, with short words counted in letters.

Vowel marks made most vocalized short words longer than five characters, so they
missed the extra generation time. V1's arabic_policy.py stays as it is.
"""

import hashlib
import sys

from prepare import here

OLD = 'if kind == "word" and len(text.strip()) <= 5:'
NEW = 'if kind == "word" and sum(c.isalpha() for c in text) <= 5:'
PIN = here / "pipeline_v2/arabic-image.json"


def policy_source():
    src = (here / "arabic_policy.py").read_text()
    if src.count(OLD) != 1:
        raise ValueError("Unexpected base Arabic policy")
    return src.replace(OLD, NEW)


def policy_sha():
    return hashlib.sha256(policy_source().encode()).hexdigest()


if __name__ == "__main__":
    sys.stdout.write(policy_source())
