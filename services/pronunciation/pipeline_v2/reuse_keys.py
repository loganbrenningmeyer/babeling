"""The canonical V2 and migration 021 hash, with no worker dependencies."""

import hashlib
import json


def key(*values):
    return hashlib.sha256(
        json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()
