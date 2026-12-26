"""Opt-in, release-pinned reads of shared catalog objects only."""
from functools import lru_cache
import json
import logging
import os
import zlib
from pathlib import Path

from sqlalchemy import text

from api.services.catalog_bucket import PublicRelease, digest

logger = logging.getLogger(__name__)

# Editions added after the first release objects. A release pin lists the ones it
# contains; the rest are read from SQL.
LATER_LANGS = frozenset(("ar", "ja", "ko", "pt"))


def released(identity, *langs):
    """Whether the pinned release holds these editions."""
    later = LATER_LANGS.intersection(langs)
    if not later:
        return True
    try:
        pin = release_pin(identity) if identity is not None else None
    except (ValueError, KeyError, TypeError, AttributeError):
        return False
    return bool(pin) and later <= set(pin.get("languages", ()))


def load_mirror_releases(root: Path, manifest: Path):
    """Extend a local reader snapshot with subsequent published catalog additions."""
    pins = json.loads(manifest.read_text(encoding="utf-8"))
    archives, previous = set(), set()
    for path in sorted((root / "releases").glob("*/published.json")):
        try:
            release = json.loads(path.read_text(encoding="utf-8"))
            for book, pin in release["pins"].items():
                # Preserve explicitly selected pilot builds. _read still checks
                # SQL release/build identity and verifies each object's digest.
                pins.setdefault(book, pin)
            chain = json.loads(path.with_name("archivepins.json").read_text(encoding="utf-8"))
            if release["archive"] == chain["new"]:
                archives.add(chain["new"])
                previous.add(chain["old"])
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            logger.warning("Incomplete local catalog release: %s", path.parent.name)
    os.environ["CATALOG_BUCKET_RELEASES"] = json.dumps(pins)
    # Only use an unambiguous archive successor, never directory timestamps.
    tips = archives - previous
    if len(tips) == 1:
        tip = tips.pop()
        if isinstance(tip, str) and len(tip) == 64 and (root / "archive/v1" / tip).is_file():
            os.environ.setdefault("CATALOG_ARCHIVE_SHA256", tip)


class _Mirror:
    """Read the same checksum-pinned objects from the local catalog backup."""
    def __init__(self, root):
        self.root = Path(root).resolve()

    def get_object(self, *, Bucket, Key):
        # The backup omits the bucket's copies/ prefix on the original snapshot.
        path = (self.root / Key.removeprefix("copies/")).resolve()
        # The original local snapshot predates the bucket generation suffix.
        if Key.startswith("copies/2026-12-12-01/") and not path.exists():
            path = (self.root / "2026-12-12" / Key.removeprefix("copies/2026-12-12-01/")).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("Invalid catalog mirror key")
        return {"Body": path.open("rb")}


@lru_cache(maxsize=1)
def _client():
    if root := os.getenv("BABELING_CATALOG_MIRROR"):
        return _Mirror(root)

    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3", endpoint_url=os.environ["AWS_ENDPOINT_URL"],
        region_name=os.environ["AWS_DEFAULT_REGION"],
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
        config=Config(s3={"addressing_style": "virtual"}, connect_timeout=1,
                      read_timeout=2, retries={"total_max_attempts": 1}),
    )


@lru_cache(maxsize=64)
def _release(book, key, checksum):
    bucket = "mirror" if os.getenv("BABELING_CATALOG_MIRROR") else os.environ["AWS_S3_BUCKET_NAME"]
    return PublicRelease(_client(), bucket,
                         {"key": key, "sha256": checksum}, book)


@lru_cache(maxsize=2)
def _pins(config):
    return json.loads(config)


def release_pin(identity):
    """During a rolling publication, SQL selects one of two verified manifests."""
    for name in ("CATALOG_BUCKET_RELEASES", "CATALOG_BUCKET_TRANSITION"):
        config = os.getenv(name)
        if not config:
            continue
        pin = _pins(config).get(identity.book_id)
        if (pin and pin.get("release") == identity.catalog_release
                and pin.get("build") == identity.build_signature):
            return pin
    return None


def _read(identity, lookup):
    # A SQL error must propagate. Only object/config failures can use the
    # existing database path without rolling back the current transaction.
    if identity is None:
        return None

    sdk_errors = ()
    if not os.getenv("BABELING_CATALOG_MIRROR"):
        try:
            from botocore.exceptions import BotoCoreError, ClientError
        except ImportError:
            logger.warning("Catalog bucket SDK unavailable")
            return None
        sdk_errors = (BotoCoreError, ClientError)

    try:
        pin = release_pin(identity)
        if not pin:
            return None
        result = lookup(_release(identity.book_id, pin["key"], pin["sha256"]))
        logger.debug("Catalog bucket hit for %s", identity.book_id)
        return result
    except (sdk_errors + (OSError, EOFError, zlib.error, ValueError,
            KeyError, TypeError, AttributeError, IndexError)) as exc:
        logger.warning("Catalog bucket fallback for %s (%s)", identity.book_id, type(exc).__name__)
        return None


def bucket_page(db, row):
    if row is None or not os.getenv("CATALOG_BUCKET_RELEASES"):
        return None
    identity = db.execute(text("""
        SELECT e.book_id, b.catalog_release, b.build_signature, p.document_id, p.id AS page_id, p.page_number
          FROM document_pages p
          JOIN catalog_editions e ON e.document_id=p.document_id AND e.lang=:reading
          JOIN catalog_books b ON b.book_id=e.book_id
          JOIN catalog_language_pairs l ON l.book_id=e.book_id AND l.reading_lang=e.lang
                                       AND l.reference_lang=:reference
         WHERE p.id=:page_id
    """), dict(page_id=row.document_page_id, reading=row.src_lang, reference=row.tgt_lang)).one_or_none()

    return published_bucket_page(identity, row.src_lang, row.tgt_lang, row)


def bucket_image(db, row):
    if not os.getenv("CATALOG_BUCKET_RELEASES") or row.catalog_payload_id is None:
        return None
    identity = db.execute(text("""
        SELECT e.book_id, e.lang, b.catalog_release, b.build_signature
          FROM catalog_editions e JOIN catalog_books b ON b.book_id=e.book_id
         WHERE e.document_id=:document_id
    """), dict(document_id=row.document_id)).one_or_none()

    def lookup(release):
        data = release.image(identity.lang, row.id)
        if len(data) != row.byte_length or digest(data) != row.content_sha256:
            raise ValueError("Stale catalog image")
        return data

    return _read(identity, lookup)


def published_bucket_page(identity, reading, reference, row):
    """Use the pinned release for shared pages, even when SQL holds older links.

    Both callers resolve the current edition, permitted pair and exact page first.
    Personal translations are handled separately before this shared lookup.
    """
    if not os.getenv("CATALOG_BUCKET_RELEASES") or not released(identity, reading, reference):
        return None

    def lookup(release):
        page = release.page(identity.page_number, reading, reference)
        doc = page["document"]
        if (doc["document_id"] != identity.document_id or doc["pages"][0]["id"] != identity.page_id
                or page["reference"] != (row.translated_text if row else "")
                or bool(page["alignment"]) != bool(row)):
            raise ValueError("Stale published page")
        return page

    return _read(identity, lookup)


def saved_bucket_document(db, doc, page_number):
    """Resolve only current editions after the membership check in load_document."""
    if page_number is None or not os.getenv("CATALOG_BUCKET_RELEASES"):
        return None
    number = max(1, min(page_number, doc.total_pages))
    identity = db.execute(text("""
        SELECT b.book_id, b.catalog_release, b.build_signature, p.id AS page_id
          FROM catalog_editions e JOIN catalog_books b ON b.book_id=e.book_id
          JOIN document_pages p ON p.document_id=e.document_id
         WHERE e.document_id=:doc AND e.lang=:lang AND p.page_number=:number
    """), dict(doc=doc.id, lang=doc.src_lang, number=number)).one_or_none()

    def lookup(release):
        document = release.document(number, doc.src_lang)
        if document["document_id"] != doc.id or document["pages"][0]["id"] != identity.page_id:
            raise ValueError("Stale saved edition")
        return document

    return _read(identity, lookup)


def bucket_cover(db, *, cover_id=None, book_id=None):
    if not os.getenv("CATALOG_BUCKET_RELEASES"):
        return None
    identity = db.execute(text("""
        SELECT b.book_id, b.catalog_release, b.build_signature, d.editorial_cover_id
          FROM catalog_books b JOIN catalog_editions e
            ON e.book_id=b.book_id AND e.lang=b.original_lang
          JOIN documents d ON d.id=e.document_id
         WHERE d.editorial_cover_id IS NOT NULL
           AND (d.editorial_cover_id=:cover OR b.book_id=:book)
         LIMIT 1
    """), dict(cover=cover_id, book=book_id)).first()

    def lookup(release):
        data = release.cover()
        if digest(data) != identity.editorial_cover_id:
            raise ValueError("Stale cover")
        return data

    return _read(identity, lookup)
