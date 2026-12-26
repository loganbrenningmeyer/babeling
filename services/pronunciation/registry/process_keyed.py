"""Start a fresh keyed B.4 run without changing the live JSON worker or its recipe."""

import base64
import io
import json
import os
import subprocess
import tarfile
import tempfile
import zlib
from pathlib import Path

import minimal_holds
import offline_alignment
import process_selection as renderer
from mfa_provider import MODELS, WORD, Provider, digest, require

WORKER = Path(__file__).with_name("mfa_keyed_remote.py").read_bytes()
VERSION = renderer.catalog.key(
    "mfa345-keyed-v1",
    digest(WORKER),
    offline_alignment.model_hash(),
    digest(Path(offline_alignment.__file__).read_bytes()),
    digest(Path(minimal_holds.__file__).read_bytes()),
    digest(Path(__file__).read_bytes()),
    digest(Path(renderer.mfa_provider.__file__).read_bytes()),
    digest(Path(__file__).with_name("mfa_words.py").read_bytes()),
)
ROOT = renderer.HOME / ("mfa-keyed-" + VERSION[:16])


class KeyedProvider(Provider):
    def prepare(self, items, offline=False):
        ready = []
        for ref, v, t in dict.fromkeys(items):
            if not self.get(ref[2], v, t):
                try:
                    minimal_holds.source(ref)
                except ValueError as exc:
                    if str(exc) not in ("missing_media", "corrupt_media"):
                        raise
                    continue
                ready.append((ref, v, t))
        super().prepare(ready, offline)

    def run_batch(self, host, locale, chunk):
        hashes, entries = super().run_batch(host, locale, chunk)
        missing = [job for job in chunk if not entries.get(job[0][2])]
        if missing:
            second, retry = super().run_batch(host, locale, missing)
            require(second == hashes, "MFA model drift")
            entries.update(retry)
        return hashes, entries

    @staticmethod
    def key(h, v, t):
        return renderer.catalog.key(VERSION, MODELS.get(v[:4]), h, v, t)


def remote(items, stores, models, host="pc"):
    script = base64.b64encode(zlib.compress(WORKER)).decode()
    command = f"""wsl -e /home/logan/work/alice-align-1222/mfaenv/bin/python -c "import base64,zlib;exec(zlib.decompress(base64.b64decode('{script}')))" """
    with tempfile.TemporaryFile() as stream:
        labels = {}
        with tarfile.open(fileobj=stream, mode="w") as tf:
            for (campaign, _, h), v, t in items:
                path = stores[campaign] / h[:2] / h[2:4] / (h + ".flac")
                require(digest(path.read_bytes()) == h, "Local master drift")
                tf.add(path, arcname=h + ".flac")
                labels[h] = [v, " ".join(WORD.findall(t)).lower()]
            deadline = float(os.environ.get("B4_DEADLINE", "0"))
            payload = json.dumps(
                {"items": labels, "models": models, "deadline": deadline}
            ).encode()
            info = tarfile.TarInfo("jobs.json")
            info.size = len(payload)
            tf.addfile(info, io.BytesIO(payload))
        stream.seek(0)
        raw = subprocess.check_output(
            [
                "ssh",
                "-o",
                "BatchMode=yes",
                "-o",
                "ConnectTimeout=10",
                "-o",
                "ServerAliveInterval=30",
                "pc",
                command,
            ]
            if host == "pc"
            else [
                str(Path.home() / ".babeling-mfa345/bin/python"),
                "-c",
                WORKER.decode(),
            ],
            stdin=stream,
            timeout=1800,
        )
    hashes, output = json.loads(raw)
    require(set(output) == set(labels), "No matching MFA outputs")
    hashes["extraction"] = VERSION
    return hashes, output


def main():
    # This entry point owns its interpreter. Reuse the scheduler, retry policy,
    # renderer and validation gates, keeping their live source files unchanged.
    renderer.OUT = ROOT
    renderer.MFA = minimal_holds.FAMILY
    renderer.aligned_items = minimal_holds.aligned_items
    renderer.mfa_provider.remote = remote
    renderer.mfa_provider.Provider = KeyedProvider
    print("Keyed MFA staging", ROOT, flush=True)
    renderer.main()


if __name__ == "__main__":
    main()
