"""Search the local Gutenberg RDF snapshot used by Find a Book."""
import json
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request

router = APIRouter()
DATABASE = Path(os.environ.get("GUTENBERG_CATALOG_PATH") or (Path(__file__).resolve().parents[3] / ".local/gutenberg.sqlite")).resolve()
PAGE_SIZE = 32


@router.get("/gutenberg-catalog")
def search_books(request: Request, search: str = Query("", max_length=300),
                 author: str = Query("", max_length=150), languages: str = Query("", max_length=150),
                 page: int = Query(1, ge=1, le=100000)):
    if not DATABASE.is_file():
        raise HTTPException(503, "The Gutenberg catalog is being prepared. Please try again later.")
    clauses = []
    for columns, value in (("{title authors}", search), ("authors", author)):
        words = re.findall(r"[^\W_]+", value)
        if words:
            clauses.append(f"{columns} : (" + " AND ".join(f'"{word}"*' for word in words) + ")")
        elif value.strip():
            return {"count": 0, "books": [], "next": None, "previous": None, "page": page}
    if languages:
        codes = languages.lower().split(",")
        if any(not re.fullmatch("[a-z]{2,3}", code) for code in codes):
            raise HTTPException(400, "Invalid language filter")
        clauses.append("languages : (" + " OR ".join(codes) + ")")
    matches = "SELECT DISTINCT work_id FROM editions"
    params = []
    if clauses:
        matches += " JOIN search ON search.rowid = editions.id WHERE search MATCH ?"
        params.append(" AND ".join(clauses))

    offset = (page - 1) * PAGE_SIZE
    with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] < 2:
            raise HTTPException(503, "Rebuild the edition index with python3 scripts/build_gutenberg_search.py")
        count = db.execute(f"SELECT count(*) FROM ({matches})", params).fetchone()[0]
        rows = db.execute(f"""
            SELECT record FROM books WHERE id IN ({matches})
            ORDER BY downloads DESC, id LIMIT ? OFFSET ?
        """, [*params, PAGE_SIZE, offset])
        books = [json.loads(record) for record, in rows]

    def page_link(number):
        return "/api/gutenberg-catalog?" + request.url.include_query_params(page=number).query

    return {"books": books, "count": count, "page": page,
            "next": page_link(page + 1) if offset + PAGE_SIZE < count else None,
            "previous": page_link(page - 1) if page > 1 else None}
