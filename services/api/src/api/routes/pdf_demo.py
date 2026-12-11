import hashlib
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import pymupdf
from fastapi import APIRouter, File, Header, HTTPException, Query, UploadFile

from api.parsing.pdf.preview import preview_page

router = APIRouter(prefix="/pdf-demo", tags=["pdf-demo"])
MAX_BYTES = 20 * 1024 * 1024


@router.post("")
def pdf_demo(file: UploadFile = File(...), page: int = Query(1, ge=1)):
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Choose a PDF of 20 MiB or less for this demo.")
    if not data:
        raise HTTPException(422, "The uploaded file is empty.")
    try:
        with pymupdf.open(stream=data) as doc:
            if not doc.is_pdf or doc.needs_pass:
                raise HTTPException(422, "Choose an unlocked PDF.")
            if page > len(doc):
                raise HTTPException(422, "This page does not exist.")
            return preview_page(doc, page)
    except (pymupdf.FileDataError, RuntimeError, ValueError) as exc:
        raise HTTPException(422, "This PDF page could not be read.") from exc


# The demo has browser-private documents, independent of library accounts.
# The web route supplies a random HttpOnly owner cookie on each request.
LAYOUT_VERSION = 6
STORE_PATH = Path(__file__).resolve().parents[3] / ".local" / "pdf-demo.sqlite"


@contextmanager
def store():
    STORE_PATH.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(STORE_PATH, timeout=20)
    try:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS pdf (owner TEXT, id TEXT, data BLOB, PRIMARY KEY(owner,id))")
            db.execute("CREATE TABLE IF NOT EXISTS page (owner TEXT,id TEXT,n INTEGER,version INTEGER,layout TEXT, PRIMARY KEY(owner,id,n,version))")
            yield db
    finally:
        db.close()


def owner_id(key):
    return hashlib.sha256(key.encode()).hexdigest()


@router.post("/documents")
def import_demo_pdf(file: UploadFile, x_demo_owner: str = Header(min_length=32)):
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Choose a PDF of 20 MiB or less.")
    try:
        with pymupdf.open(stream=data) as doc:
            if not doc.is_pdf or doc.needs_pass or not len(doc):
                raise ValueError()
            count = len(doc)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(422, "Choose a readable, unlocked PDF.") from exc
    key = hashlib.sha256(data).hexdigest()
    with store() as db:
        db.execute("INSERT OR IGNORE INTO pdf VALUES(?,?,?)", (owner_id(x_demo_owner), key, data))
    return {"id": key, "count": count, "name": file.filename or "PDF"}


@router.get("/documents/{key}/pages/{number}")
def saved_demo_page(key: str, number: int, x_demo_owner: str = Header(min_length=32)):
    owner = owner_id(x_demo_owner)
    params = (owner, key, number, LAYOUT_VERSION)
    with store() as db:
        row = db.execute("SELECT layout FROM page WHERE owner=? AND id=? AND n=? AND version=?", params).fetchone()
        if row:
            return json.loads(row[0])
        row = db.execute("SELECT data FROM pdf WHERE owner=? AND id=?", (owner, key)).fetchone()
        if not row:
            raise HTTPException(404, "This PDF is unavailable. Upload it to reopen it.")
        with pymupdf.open(stream=row[0], filetype="pdf") as doc:
            if not 1 <= number <= len(doc):
                raise HTTPException(404, "Page does not exist.")
            layout = preview_page(doc, number)
        layout["version"] = LAYOUT_VERSION
        db.execute("INSERT OR IGNORE INTO page VALUES(?,?,?,?,?)", (*params, json.dumps(layout)))
        return layout
