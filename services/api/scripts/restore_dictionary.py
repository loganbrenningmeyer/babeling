"""Restore the pinned V3 dictionary from the private bucket on an empty volume."""
import gzip
import hashlib
import os
from pathlib import Path
import sqlite3
from contextlib import closing
from tempfile import TemporaryDirectory

SHA256 = "553925fd5b56b070308f2470b0e0a2074d9ef24ff7fab85288cc84db7fcc1fd2"


def validate(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA user_version").fetchone() != (3,):
            raise RuntimeError("Expected a V3 reader dictionary")
        db.execute("SELECT spelling, source_id FROM dict_entries LIMIT 1")


def restore(path):
    if path.is_file():
        validate(path)
        return

    import boto3
    from botocore.config import Config

    s3 = boto3.client("s3", endpoint_url=os.environ["AWS_ENDPOINT_URL"],
                      region_name=os.environ["AWS_DEFAULT_REGION"],
                      config=Config(s3={"addressing_style": "virtual"}))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".sqlite.tmp")
    try:
        with TemporaryDirectory() as folder:
            archive = Path(folder) / "dictionary.gz"
            s3.download_file(os.environ["AWS_S3_BUCKET_NAME"], f"dictionary/{SHA256}.sqlite.gz", str(archive))
            with gzip.open(archive, "rb") as src, tmp.open("wb") as out:
                digest = hashlib.sha256()
                while chunk := src.read(1024 * 1024):
                    digest.update(chunk)
                    out.write(chunk)
                out.flush()
                os.fsync(out.fileno())
            if digest.hexdigest() != SHA256:
                raise RuntimeError("Dictionary checksum mismatch")
            validate(tmp)
            os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    restore(Path(os.environ.get("DEFINITIONS_DB_PATH", "/mnt/data/definitions.sqlite")))
