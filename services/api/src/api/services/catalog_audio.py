"""Recorded catalog speech from one pinned, immutable audio release.

CATALOG_AUDIO_RELEASE is {"key", "sha256"} of the release's root manifest. Every
object below it is named by checksum, so the pin alone switches or rolls back all
audio. Nothing here reads the database or generates speech.
"""

import base64
import gzip
import json
import logging
import os
import re
import struct
import zlib
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from hashlib import sha256
from itertools import pairwise

from api.services import catalog_storage

logger = logging.getLogger(__name__)
SCOPES = {"word": "w", "sentence": "s", "paragraph": "p"}
_pool = ThreadPoolExecutor(8, thread_name_prefix="catalog-audio")


class Unavailable(Exception):
    """No recording for this request. The reader may use live speech."""


def _pin():
    config = os.getenv("CATALOG_AUDIO_RELEASE")
    return tuple(json.loads(config)[k] for k in ("key", "sha256")) if config else None


@lru_cache(maxsize=1)
def _store():
    """A local folder when BABELING_CATALOG_AUDIO is set, otherwise the catalog bucket."""
    if root := os.getenv("BABELING_CATALOG_AUDIO"):
        return catalog_storage._Mirror(root), "mirror"
    return catalog_storage._client(), os.environ["AWS_S3_BUCKET_NAME"]


def _get(key, span=None):
    client, bucket = _store()
    if isinstance(client, catalog_storage._Mirror):
        with client.get_object(Bucket=bucket, Key=key)["Body"] as body:
            if span is None:
                return body.read()
            body.seek(span[0])
            return body.read(span[1])
    extra = {} if span is None else {"Range": f"bytes={span[0]}-{span[0] + span[1] - 1}"}
    with client.get_object(Bucket=bucket, Key=key, **extra)["Body"] as body:
        return body.read()


def _manifest(key, checksum):
    blob = _get(key)
    if sha256(blob).hexdigest() != checksum:
        raise ValueError("Audio manifest checksum mismatch")
    value = json.loads(gzip.decompress(blob))
    if value["version"] != 1:
        raise ValueError("Unknown audio release version")
    return value


_root = lru_cache(maxsize=2)(_manifest)
_book = lru_cache(maxsize=32)(_manifest)
_page = lru_cache(maxsize=128)(_manifest)


@lru_cache(maxsize=512)
def _clip(key, at, size, digest):
    blob = _get(key, (at, size))
    if sha256(blob).hexdigest()[:16] != digest:
        raise ValueError("Audio clip checksum mismatch")
    return blob


def _frames(blob):
    """Raw AAC frames without their ADTS headers."""
    out, at = [], 0
    while at < len(blob):
        if blob[at] != 0xFF or blob[at + 1] & 0xF7 != 0xF1:
            raise ValueError("Bad audio frame")
        size = (blob[at + 3] & 3) << 11 | blob[at + 4] << 3 | blob[at + 5] >> 5
        out.append(blob[at + 7 : at + size])
        at += size
    return out


def m4a(frames, rate, frame):
    """A complete M4A file. The edit list skips the first, silent frame."""

    def box(kind, *parts):
        body = b"".join(parts)
        return struct.pack(">I4s", 8 + len(body), kind) + body

    def full(kind, flags, *parts):
        return box(kind, struct.pack(">I", flags), *parts)

    def tag(number, body):
        return bytes([number, 0x80, 0x80, 0x80, len(body)]) + body

    length = len(frames) * frame
    heard = length - frame
    index = [96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000].index(rate)
    config = struct.pack(">H", 2 << 11 | index << 7 | 1 << 3)  # AAC-LC, mono
    matrix = struct.pack(">9I", 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)
    esds = full(b"esds", 0, tag(3, b"\0\0\0" + tag(4, b"\x40\x15" + bytes(11) + tag(5, config)) + tag(6, b"\x02")))
    entry = box(b"mp4a", bytes(6), struct.pack(">H8xHHI", 1, 1, 16, 0), struct.pack(">I", rate << 16), esds)

    def tables(offset):
        return box(
            b"stbl",
            full(b"stsd", 0, struct.pack(">I", 1), entry),
            full(b"stts", 0, struct.pack(">III", 1, len(frames), frame)),
            full(b"stsc", 0, struct.pack(">IIII", 1, 1, len(frames), 1)),
            full(b"stsz", 0, struct.pack(">II", 0, len(frames)), struct.pack(f">{len(frames)}I", *map(len, frames))),
            full(b"stco", 0, struct.pack(">II", 1, offset)),
        )

    def moov(offset):
        return box(
            b"moov",
            full(b"mvhd", 0, struct.pack(">IIIIIH10x", 0, 0, rate, heard, 0x10000, 0x100), matrix, bytes(24),
                 struct.pack(">I", 2)),
            box(
                b"trak",
                full(b"tkhd", 7, struct.pack(">IIIII8xHHHH", 0, 0, 1, 0, heard, 0, 0, 0x100, 0), matrix, bytes(8)),
                box(b"edts", full(b"elst", 0, struct.pack(">IIiI", 1, heard, frame, 0x10000))),
                box(
                    b"mdia",
                    full(b"mdhd", 0, struct.pack(">IIIIHH", 0, 0, rate, length, 0x55C4, 0)),
                    full(b"hdlr", 0, bytes(4), b"soun", bytes(12), b"\0"),
                    box(b"minf", full(b"smhd", 0, bytes(4)),
                        box(b"dinf", full(b"dref", 0, struct.pack(">I", 1), full(b"url ", 1))), tables(offset)),
                ),
            ),
        )

    head = box(b"ftyp", b"M4A ", struct.pack(">I", 0), b"M4A mp42isom")
    return head + moov(len(head) + len(moov(0)) + 8) + box(b"mdat", *frames)


def voices(book):
    """{language: [voice]} recorded for a book, default voice first. Empty without recordings."""
    pin = _pin()
    if pin is None:
        return {}
    try:
        root = _root(*pin)
        entry = root["books"].get(book)
        if entry is None:
            return {}
        pages = _book(entry["key"], entry["sha256"])["pages"]
        return {lang: names for lang, names in root["voices"].items() if lang in pages}
    except _storage_errors() as error:
        logger.warning("Catalog audio list failed for %s (%s)", book, type(error).__name__)
        return {}


def _storage_errors():
    errors = (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError, IndexError, AttributeError)
    try:
        from botocore.exceptions import BotoCoreError, ClientError
    except ImportError:
        return errors
    return (*errors, BotoCoreError, ClientError)


def _spot(page, kind, tokens, text):
    """The unit that is exactly this selection.

    A tapped word may carry its punctuation. Tapping one piece of a word recorded
    whole, such as the "n't" of "don't", plays the whole word.
    """
    lo, hi = tokens
    if kind == "w":
        touched = [(n, u) for n, u in enumerate(page["units"]["w"]) if u[0] < hi and lo < u[1]]
        if len(touched) != 1:
            return None
        n, unit = touched[0]
        bare = _said(re.sub(r"^[\W_]+|[\W_]+$", "", text))
        if lo <= unit[0] and unit[1] <= hi:
            return n if unit[2] in (_said(text), bare) else None
        piece = max(lo, unit[0])
        if len(unit) < 4 or min(hi, unit[1]) - piece != 1:
            return None
        return n if unit[3][piece - unit[0]] == bare else None
    return next((n for n, unit in enumerate(page["units"][kind])
                 if unit[:2] == [lo, hi] and unit[2] == _said(text)), None)


def _said(text):
    return sha256(text.strip().encode()).hexdigest()[:8]


def _parts(page, voice, kind, spot):
    """[(clip, pause after it, cues)] of one unit. A paragraph is its sentences in order."""
    value = page["voices"][voice][kind][spot]
    if value is None:
        return None
    if kind == "w":
        return [(value, 0, [])]
    if kind == "s" or not value or isinstance(value[0], list):
        return [tuple(part) for part in value]
    return [_parts(page, voice, "s", n) for n in value]


def speech(book, page_number, lang, scope, tokens, text, voice=None):
    """(M4A bytes, word timings) for one exact selection on one published page.

    Raises Unavailable when this selection has no recording. A storage failure is
    also Unavailable, so the reader can still speak.
    """
    pin = _pin()
    if pin is None or scope not in SCOPES:
        raise Unavailable("off")
    try:
        root = _root(*pin)
        listed = root["voices"].get(lang, [])
        if book not in root["books"] or not listed:
            raise Unavailable("book")
        if voice is not None and voice not in listed:
            raise Unavailable("voice")
        entry = root["books"][book]
        entry = _book(entry["key"], entry["sha256"])["pages"].get(lang, {}).get(str(page_number))
        if entry is None:
            raise Unavailable("page")
        page = _page(entry["key"], entry["sha256"])
        kind = SCOPES[scope]
        spot = _spot(page, kind, tokens, text)
        if spot is None:
            raise Unavailable("selection")
        # An explicit choice is respected. Otherwise any voice beats a different engine.
        parts = None
        for name in [voice] if voice else listed:
            if name in page["voices"] and (parts := _parts(page, name, kind, spot)):
                break
        if not parts:
            raise Unavailable("recording")
        if kind == "w":  # highlight what was tapped, not the rest of a longer word
            parts = [(parts[0][0], 0, [[*tokens, 0, None]])]
        return _join(root, page, parts, tokens[0])
    except _storage_errors() as error:
        logger.warning("Catalog audio failed for %s (%s)", book, type(error).__name__)
        raise Unavailable("storage") from error


def _join(root, page, parts, base):
    rate, frame = root["rate"], root["frame"]
    if isinstance(parts[0], list):  # sentences of a paragraph, with a pause between them
        flat = []
        for n, sentence in enumerate(parts):
            flat += sentence[:-1]
            clip, pause, cues = sentence[-1]
            flat.append((clip, root["gap_ms"] if n < len(parts) - 1 else pause, cues))
        parts = flat
    silence = _frames(base64.b64decode(root["silence"]))[0]

    def load(part):
        pack, at, size, count, digest = page["clips"][part[0]]
        name = page["packs"][pack]
        found = _frames(_clip(f"catalog-audio/v1/packs/{name[:2]}/{name}.aac", at, size, digest))
        if len(found) != count:
            raise ValueError("Wrong frame count")
        return found

    frames, timings = [], []
    for (_, pause, cues), found in zip(parts, list(_pool.map(load, parts)), strict=True):
        start = len(frames) * frame / rate
        for lo, hi, a, b in cues:
            end = (len(found) - 1) * frame / rate if b is None else b / 1000
            timings.append(dict(word="", start=round(start + a / 1000, 3), end=round(start + end, 3),
                                tokens=[lo - base, hi - base]))
        frames += found
        # Each clip already opens with one silent frame.
        frames += [silence] * max(0, round(pause * rate / 1000 / frame) - 1 if pause else 0)
    for now, following in pairwise(timings):  # a highlight ends when the next begins
        now["end"] = max(now["start"], min(now["end"], following["start"]))
    return m4a(frames, rate, frame), timings
