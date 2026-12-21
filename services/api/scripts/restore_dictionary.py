"""Restore the pinned V3 dictionary from the private bucket on a versioned volume path."""
import gzip
import hashlib
import os
from pathlib import Path
import sqlite3
from contextlib import closing
from tempfile import TemporaryDirectory

SHA256 = "553925fd5b56b070308f2470b0e0a2074d9ef24ff7fab85288cc84db7fcc1fd2"
ARABIC_SHA256 = "617024968ec2c481a7b212d917fd34c5189e18f61236bbcc721a45a517f7bbb4"
KOREAN_SHA256 = "20effbb9d74ab45cfb38cf88363b524cc65a1119337eb1420afea320025bee5a"


JAPANESE_SHA256 = "4188dd43edcfe17d624c5f046c501f989d76c2f909a55395b7fe830f05c23996"


PORTUGUESE_SHA256 = "64097973b943eaa9e64901eb60ab3037470ab41bab417588cfda9a27f0dd6673"
PORTUGUESE_FILENAME = f"definitions-pt-{PORTUGUESE_SHA256[:8]}.sqlite"


def validate(path, arabic=False, korean=False, japanese=False, portuguese=False):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA user_version").fetchone() != (3,):
            raise RuntimeError("Expected a V3 reader dictionary")
        db.execute("SELECT spelling, source_id FROM dict_entries LIMIT 1")
        if portuguese:
            for lang in ("en", "es", "it", "de", "fr", "ar", "ko", "ja"):
                if not db.execute(
                    "SELECT 1 FROM dict_entries WHERE lang='pt' AND lemma='livro' AND gloss_lang=?", (lang,)
                ).fetchone() or not db.execute(
                    "SELECT 1 FROM dict_entries WHERE lang=? AND gloss_lang='pt' LIMIT 1", (lang,)
                ).fetchone():
                    raise RuntimeError(f"Missing Portuguese dictionary pair with {lang}")
        if japanese or portuguese:
            for lang in ("en", "es", "it", "de", "fr", "ar", "ko"):
                if not db.execute(
                    "SELECT 1 FROM dict_entries WHERE lang='ja' AND lemma='本' AND gloss_lang=?", (lang,)
                ).fetchone() or not db.execute(
                    "SELECT 1 FROM dict_entries WHERE lang=? AND gloss_lang='ja' LIMIT 1", (lang,)
                ).fetchone():
                    raise RuntimeError(f"Missing Japanese dictionary pair with {lang}")
        if korean or japanese or portuguese:
            for lang in ("en", "es", "it", "de", "fr", "ar"):
                if not db.execute(
                    "SELECT 1 FROM dict_entries WHERE lang='ko' AND lemma='책' AND gloss_lang=?", (lang,)
                ).fetchone() or not db.execute(
                    "SELECT 1 FROM dict_entries WHERE lang=? AND gloss_lang='ko' LIMIT 1", (lang,)
                ).fetchone():
                    raise RuntimeError(f"Missing Korean dictionary pair with {lang}")
        if (arabic or korean or japanese or portuguese) and not db.execute(
            "SELECT vocalized, ipa, kind, evidence_id FROM ar_reading WHERE form='ذهب' LIMIT 1"
        ).fetchone():
            raise RuntimeError("Missing Arabic dictionary readings")


def restore(path):
    arabic = os.environ.get("BABELING_ARABIC_BETA") == "1"
    korean = os.environ.get("BABELING_KOREAN_BETA") == "1"
    japanese = os.environ.get("BABELING_JAPANESE_BETA") == "1"
    # Stage the nine-language snapshot independently of public reader switches.
    portuguese = path.name == PORTUGUESE_FILENAME or os.environ.get("BABELING_PORTUGUESE_BETA") == "1"
    expected = (
        PORTUGUESE_SHA256 if portuguese else
        JAPANESE_SHA256 if japanese else
        KOREAN_SHA256 if korean else
        ARABIC_SHA256 if arabic else SHA256
    )
    if path.is_file():
        if arabic or korean or japanese or portuguese:
            with path.open("rb") as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != expected:
                    raise RuntimeError("Unexpected dictionary checksum. Set DEFINITIONS_DB_PATH to a fresh release path.")
        validate(path, arabic, korean, japanese, portuguese)
        return

    import boto3
    from botocore.config import Config

    s3 = boto3.client("s3", endpoint_url=os.environ["AWS_ENDPOINT_URL"],
                      region_name=os.environ["AWS_DEFAULT_REGION"],
                      config=Config(s3={"addressing_style": "virtual"}))
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as staging:
        tmp = Path(staging) / "definitions.sqlite"
        with TemporaryDirectory() as folder:
            archive = Path(folder) / "dictionary.gz"
            s3.download_file(os.environ["AWS_S3_BUCKET_NAME"], f"dictionary/{expected}.sqlite.gz", str(archive))
            with gzip.open(archive, "rb") as src, tmp.open("wb") as out:
                digest = hashlib.sha256()
                while chunk := src.read(1024 * 1024):
                    digest.update(chunk)
                    out.write(chunk)
                out.flush()
                os.fsync(out.fileno())
            if digest.hexdigest() != expected:
                raise RuntimeError("Dictionary checksum mismatch")
            validate(tmp, arabic, korean, japanese, portuguese)
            os.replace(tmp, path)


if __name__ == "__main__":
    restore(Path(os.environ.get("DEFINITIONS_DB_PATH", "/mnt/data/definitions.sqlite")))
