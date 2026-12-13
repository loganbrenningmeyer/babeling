"""Private fallback for immutable SQL payload IDs after reader authorization."""
from bisect import bisect_right
from functools import lru_cache
import gzip
import json
import logging
import os
import re
import zlib

from fastapi import HTTPException

from api.services.catalog_bucket import digest, verified_get
from api.services.catalog_storage import _client

logger = logging.getLogger(__name__)


def _fetch(checksum):
    if not re.fullmatch("[0-9a-f]{64}", checksum):
        raise ValueError("Invalid catalog archive checksum")
    bucket = "mirror" if os.getenv("BABELING_CATALOG_MIRROR") else os.environ["AWS_S3_BUCKET_NAME"]
    return verified_get(_client(), bucket, {"key": f"archive/v1/{checksum}", "sha256": checksum})


@lru_cache(maxsize=2)
def _index(pin):
    manifest = json.loads(_fetch(pin))
    if manifest["version"] != 1:
        raise ValueError("Unknown catalog archive version")
    groups = manifest["groups"]
    return sorted(map(int, groups)), groups, manifest["images"]


@lru_cache(maxsize=4)
def _records(checksum):
    records = {}
    for line in gzip.decompress(_fetch(checksum)).split(b"\n"):
        header, alignment = line.split(b"\t", 1)
        ident, src, tgt, preview = json.loads(header)
        records[ident] = (src, tgt, preview, alignment)
    return records


def archived_payload(row, *, image=False):
    """An enabled archive never retries against the foreign database."""
    sdk_errors = ()
    if not os.getenv("BABELING_CATALOG_MIRROR"):
        from botocore.exceptions import BotoCoreError, ClientError

        sdk_errors = (BotoCoreError, ClientError)

    ident = row.catalog_payload_id
    try:
        starts, groups, images = _index(os.environ["CATALOG_ARCHIVE_SHA256"])
        if image:
            checksum = images[str(ident)]
            if checksum != row.content_sha256:
                raise ValueError("Stale image")
            data = _fetch(checksum)
            if len(data) != row.byte_length:
                raise ValueError("Incorrect image size")
            return data

        pos = bisect_right(starts, ident) - 1
        if pos < 0:
            raise ValueError("Missing alignment")
        src, tgt, preview, alignment = _records(groups[str(starts[pos])])[ident]
        if (src, tgt, preview) != (row.src_lang, row.tgt_lang, digest(row.translated_text.encode())):
            raise ValueError("Stale alignment")
        data = json.loads(alignment)
        if not isinstance(data, dict) or not data:
            raise ValueError("Missing alignment")
        return data
    except (sdk_errors + (OSError, EOFError, zlib.error, KeyError, ValueError,
                          TypeError, IndexError, AttributeError)) as exc:
        logger.warning("Catalog archive read failed for %s (%s)", ident, type(exc).__name__)
        raise HTTPException(503, "Catalog payload temporarily unavailable") from exc
