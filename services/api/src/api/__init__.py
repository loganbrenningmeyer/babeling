"""Use sibling NLP packages when running the API from a source checkout."""

import sys
from pathlib import Path


def _use_checkout_packages() -> None:
    api_dir = Path(__file__).resolve().parent
    if api_dir.parts[-4:] != ("services", "api", "src", "api"):
        return
    packages = api_dir.parents[3] / "packages"
    for name in ("binaryalign", "babeling-nlp"):
        source = packages / name / "src"
        if source.is_dir():
            sys.path.insert(0, str(source))


_use_checkout_packages()
