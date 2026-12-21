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


def validate(path, arabic=False):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA user_version").fetchone() != (3,):
            raise RuntimeError("Expected a V3 reader dictionary")
        db.execute("SELECT spelling, source_id FROM dict_entries LIMIT 1")
        if arabic and not db.execute(
            "SELECT vocalized, ipa, kind, evidence_id FROM ar_reading WHERE form='ذهب' LIMIT 1"
        ).fetchone():
            raise RuntimeError("Missing Arabic dictionary readings")


def restore(path):
    arabic = os.environ.get("BABELING_ARABIC_BETA") == "1"
    expected = ARABIC_SHA256 if arabic else SHA256
    if path.is_file():
        if arabic:
            with path.open("rb") as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != expected:
                    raise RuntimeError("Unexpected Arabic dictionary checksum. Set DEFINITIONS_DB_PATH to a fresh release path.")
        validate(path, arabic)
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
            validate(tmp, arabic)
            os.replace(tmp, path)


if __name__ == "__main__":
    restore(Path(os.environ.get("DEFINITIONS_DB_PATH", "/mnt/data/definitions.sqlite")))
