"""python -m scripts.lexicon INPUT_DIRECTORY NEW_BUILD_DIRECTORY"""

import sys
from pathlib import Path

from .evidence import LANGS, extract
from .project import project_all
from .publish import publish
from .resolve import resolve_all
from .stage import stage


def build(source, dest):
    import json
    from concurrent.futures import ProcessPoolExecutor

    dest.mkdir(parents=True, exist_ok=False)
    root = dest / "input"
    stage(source, root)
    evidence = dest / "evidence"
    evidence.mkdir()
    with ProcessPoolExecutor(max_workers=5) as pool:
        list(pool.map(extract, [(l, root, evidence) for l in LANGS]))
    (evidence / "sources.json").write_text(
        json.dumps(
            {k: json.loads((root / k / "manifest.json").read_text()) for k in LANGS},
            indent=2,
        )
    )
    project_all(evidence, dest / "classified")
    resolve_all(dest / "classified", dest / "final-links")
    publish(dest)


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
