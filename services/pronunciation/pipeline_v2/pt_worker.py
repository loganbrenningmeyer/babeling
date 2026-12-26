"""Stage the temporary V2 Qwen worker without modifying the pinned V1 checkout."""

import base64
import hashlib
import subprocess

from prepare import here

from .limits import PASSAGE_CAP


def worker_source():
    # Copy the pinned worker into a temporary PC directory. Passages get the V2
    # budget. Words and the warmup keep the original policy.
    src = (here / "worker.py").read_text()
    for old, new in (
        (
            '        if opts.get("original"):\n',
            f"""        if not word and label != "warmup":
            cap = {PASSAGE_CAP}
        if opts.get("original"):
""",
        ),
        (
            "if japanese else {}),\n            gpu_stats",
            'if japanese else {"token_limit":cap}),\n            gpu_stats',
        ),
        # Group clips to save round trips. Flushing near 4 MB keeps a request
        # under the receiver's 32 MB even when the last clip is the longest allowed.
        (
            "if len(clips) == 4:",
            "if len(clips) == 8 or sum(len(c[2]) for c in clips) >= 4_000_000:",
        ),
    ):
        if src.count(old) != 1:
            raise ValueError("Unexpected base worker")
        src = src.replace(old, new)
    return src


def stage_worker():
    src = (here / "worker.py").read_text()
    patched = worker_source()
    digest = hashlib.sha256(src.encode()).hexdigest()
    setup = f"""set -e
cd ~/work/babel-v2-3a
echo '{digest}  worker.py' | sha256sum -c - >&2
tmp=$(mktemp -d)
trap 'rm -f "$tmp/worker.py" "$tmp/gpu_stdio.py"; rmdir "$tmp"' EXIT
echo '{base64.b64encode(patched.encode()).decode()}' | base64 -d > "$tmp/worker.py"
cp gpu_stdio.py "$tmp/"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=deps:. ../audio-first-a2/env/bin/python -u "$tmp/gpu_stdio.py" qwen
"""
    tmp = subprocess.check_output(
        ["ssh", "pc", 'wsl.exe bash -lc "mktemp /tmp/pt-trial.XXXXXXXX"'], text=True
    ).strip()
    if not tmp.startswith("/tmp/pt-trial.") or not tmp.split(".")[-1].isalnum():
        raise ValueError("Invalid path")
    subprocess.run(
        ["ssh", "-T", "pc", f'wsl.exe bash -lc "cat > {tmp}"'],
        input="rm -f " + tmp + "\n" + setup,
        text=True,
        check=True,
    )
    cmd = f"wsl.exe bash {tmp}"
    return cmd, hashlib.sha256(patched.encode()).hexdigest()
