"""PC-side bridge. Keep the pinned worker code and replace only HTTP transport."""

import json
import os
import sys
import time

channel = sys.stdout
sys.stdout = sys.stderr
os.environ.update(
    SUITE="fleet",
    MODEL="1.7B",
    HF_HUB_OFFLINE="1",
    SECONDS_LIMIT="3600",
    STOP_AT=str(int(time.time()) + 3600),
    OMP_NUM_THREADS="3",
)

import worker


def request(route, data):
    print(json.dumps([route, data]), file=channel, flush=True)
    line = sys.stdin.readline()
    if not line or json.loads(line).get("stop"):
        raise SystemExit
    return line


worker.request = request
if sys.argv[1] == "ar":
    import silma_worker

    silma_worker.request = request
    original = silma_worker.Renderer.cache

    def cache(self, voice, file, text):
        original(self, voice, file, text)
        prefix, frames, *_ = self.refs[voice]
        request("reference", {"voice": voice, "prefix": prefix, "frames": int(frames)})

    silma_worker.Renderer.cache = cache
    silma_worker.run()
else:
    worker.run()
