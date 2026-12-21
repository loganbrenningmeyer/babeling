"""Local-only database browser. Never mount this on the public API."""

from hashlib import sha256
import hmac
from io import BytesIO
import json
from pathlib import Path
import secrets
import socket
from typing import Literal
import os
import time

import httpx

from fastapi import Body, FastAPI, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, PositiveInt
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
import uvicorn

from api.database.dev_tunnel import database_connection


MAX_UPLOAD = 10 * 1024 * 1024

CATALOG = """
    SELECT b.book_id, b.title, b.author, b.original_lang AS src_lang,
           array_agg(e.lang ORDER BY e.lang) AS languages,
           string_agg(e.display_title, ' ' ORDER BY e.lang) AS titles,
           md5(string_agg(concat_ws(':', e.document_id, d.editorial_cover_id,
                                    d.cover_image_id), ',' ORDER BY e.lang)) AS version
    FROM catalog_books b JOIN catalog_editions e USING (book_id)
    JOIN documents d ON d.id=e.document_id
    GROUP BY b.book_id
"""


def cover_webp(data):
    try:
        with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > 25_000_000:
                raise HTTPException(413, "Choose an image under 25 megapixels.")
            if getattr(image, "is_animated", False):
                raise HTTPException(422, "Choose a still image.")
            cover = ImageOps.exif_transpose(image)
            cover.thumbnail((1600, 2400), Image.Resampling.LANCZOS)
            output = BytesIO()
            cover.convert("RGBA").save(output, "WEBP", quality=90)
            return output.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "Choose a valid JPEG, PNG or WebP image.") from exc


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user: PositiveInt
    action: Literal["account", "preferences", "library", "progress", "word", "vocabulary"]
    item: PositiveInt | None = None
    language: str | None = None


class Confirmation(Selection):
    signature: str


def rows(db, sql, **params):
    return [dict(row) for row in db.execute(text(sql), params).mappings()]


def plan(db, selection):
    """Build the same user-scoped predicates for preview and execution."""
    s = selection
    if ((s.action in ("library", "progress", "word")) != (s.item is not None)
            or (s.language is not None and (s.action != "vocabulary" or not s.language))):
        raise HTTPException(422, "Invalid deletion scope.")
    params = dict(user=s.user, item=s.item, language=s.language)
    clauses = {}
    if s.action in ("word", "vocabulary", "account"):
        clauses["glossary_items"] = (" AND id=:item" if s.action == "word" else
                                     " AND src_lang=:language" if s.language else "")
    if s.action in ("progress", "library", "account"):
        clauses["document_read_progress"] = {
            "progress": " AND id=:item",
            "library": " AND document_id IN (SELECT document_id FROM user_documents "
                       "WHERE user_id=:user AND id=:item)",
            "account": "",
        }[s.action]
    if s.action in ("library", "account"):
        clauses["user_documents"] = " AND id=:item" if s.action == "library" else ""
    if s.action in ("preferences", "account"):
        clauses["user_preferences"] = ""
    if s.action == "account":
        clauses["app_users"] = ""

    statements, versions = [], {}
    for table, extra in clauses.items():
        key = "user_id" if table == "user_preferences" else "id"
        owner = "id" if table == "app_users" else "user_id"
        scope = f"FROM {table} WHERE {owner}=:user{extra}"
        versions[table] = rows(db, f"SELECT {key}, xmin::text {scope} ORDER BY {key}", **params)
        if table == "document_read_progress":
            versions["reader_pages"] = rows(db, f"""
                SELECT progress_id, page_id, xmin::text FROM reader_pages
                WHERE progress_id IN (SELECT id {scope}) ORDER BY progress_id,page_id
            """, **params)
        statements.append(text(f"DELETE {scope}"))
    primary = {"account": "app_users", "library": "user_documents", "preferences": "user_preferences",
               "progress": "document_read_progress", "word": "glossary_items", "vocabulary": "glossary_items"}
    if not versions[primary[s.action]]:
        raise HTTPException(409, "No matching records. Refresh and try again.")
    return versions, statements, params


def production_users():
    key = os.getenv("CLERK_SECRET_KEY", "")
    issuer = "https://clerk.babeling.app"
    if not key.startswith("sk_live_") or os.getenv("CLERK_ISSUER") != issuer:
        raise RuntimeError("Load the production Clerk environment used by npm run dev:prod-auth.")
    with httpx.Client(base_url="https://api.clerk.com/v1/",
                      headers={"Authorization": f"Bearer {key}"}) as client:
        domains = client.get("domains").raise_for_status().json()["data"]
        if not any(d["frontend_api_url"] == issuer for d in domains):
            raise RuntimeError("Clerk key does not belong to Babeling production.")
        users = set()
        offset = 0
        while True:
            page = client.get("users", params={"limit": 100, "offset": offset}).raise_for_status().json()
            users.update(u["id"] for u in page)
            if len(page) < 100:
                return users
            offset += len(page)


def create_app(engine, address, token, label, clerk_ids=None):
    def check_reader(db, user):
        if clerk_ids is not None and db.scalar(
            text("SELECT clerk_user_id FROM app_users WHERE id=:id"), {"id": user}
        ) not in clerk_ids:
            raise HTTPException(404, "Reader not found.")

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    signing_key = secrets.token_bytes(32)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        headers = request.headers
        if headers.get("host") != address or headers.get("origin", f"http://{address}") != f"http://{address}":
            return PlainTextResponse("Forbidden", 403)
        if request.url.path.startswith("/api/") and not secrets.compare_digest(
                headers.get("authorization", "").encode(), f"Bearer {token}".encode()):
            return PlainTextResponse("Reopen the link printed by npm run db.", 403)
        if request.method == "POST" and request.url.path.startswith("/api/catalog/"):
            length = headers.get("content-length", "")
            if not length.isdecimal() or len(length) > 8 or int(length) > MAX_UPLOAD:
                return PlainTextResponse("Choose a file up to 10 MB.", 413)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'"
        return response

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request, error):
        return PlainTextResponse("Database operation failed. Check the connection and schema, then refresh.", 503)

    @app.get("/api/accounts")
    def accounts():
        with engine.connect() as db:
            users = rows(db, """
                SELECT a.id, a.clerk_user_id, a.created_at, a.last_seen_at, p.preferred_src_lang, p.preferred_tgt_lang,
                    (SELECT count(*) FROM user_documents WHERE user_id=a.id) AS books,
                    (SELECT count(*) FROM glossary_items WHERE user_id=a.id) AS words
                FROM app_users a LEFT JOIN user_preferences p ON p.user_id=a.id
                ORDER BY last_seen_at DESC NULLS LAST, a.id DESC
            """)
            if clerk_ids is not None:
                users = [u for u in users if u["clerk_user_id"] in clerk_ids]
            return dict(database=label, users=users)

    @app.get("/api/catalog")
    def catalog():
        with engine.connect() as db:
            return rows(db, CATALOG + " ORDER BY b.title, b.book_id")

    @app.get("/api/catalog/{book}/cover")
    def current_cover(book: str):
        with engine.connect() as db:
            data = db.scalar(text("""
                SELECT coalesce(c.data, i.data)
                FROM catalog_books b JOIN catalog_editions e
                  ON e.book_id=b.book_id AND e.lang=b.original_lang
                JOIN documents d ON d.id=e.document_id
                LEFT JOIN editorial_covers c ON c.id=d.editorial_cover_id
                LEFT JOIN document_images i ON i.id=d.cover_image_id AND i.document_id=d.id
                WHERE b.book_id=:book
            """), {"book": book})
        if not data:
            raise HTTPException(404, "No stored cover")
        return Response(bytes(data), media_type="application/octet-stream")

    @app.post("/api/catalog/{book}/cover")
    def save_cover(book: str, version: str, data: bytes = Body(media_type="application/octet-stream")):
        webp = cover_webp(data)
        params = dict(book=book, cover=sha256(webp).hexdigest(), data=webp)
        with engine.begin() as db:
            # Use the publisher's lock so a release cannot swap editions mid-edit.
            db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:book, 0))"), params)
            lookup = f"SELECT version FROM ({CATALOG}) books WHERE book_id=:book"
            current = db.scalar(text(lookup), params)
            if not current:
                raise HTTPException(404, "Catalog book not found.")
            if current != version:
                raise HTTPException(409, "This book changed. Refresh and review its cover again.")
            db.execute(text("""
                INSERT INTO editorial_covers (id, data) VALUES (:cover, :data)
                ON CONFLICT (id) DO NOTHING
            """), params)
            db.execute(text("""
                UPDATE documents SET editorial_cover_id=:cover
                WHERE id IN (SELECT document_id FROM catalog_editions WHERE book_id=:book)
                  AND editorial_cover_id IS DISTINCT FROM :cover
            """), params)
            return dict(version=db.scalar(text(lookup), params))

    @app.get("/api/documents")
    def documents():
        with engine.connect() as db:
            return rows(db, """
                SELECT d.id, d.title, d.source_kind, d.src_lang, d.total_pages,
                       d.source_filename, d.source_file_author, d.created_at,
                       (SELECT count(*) FROM user_documents WHERE document_id=d.id) AS readers,
                       t.translations, c.catalog_languages
                FROM documents d LEFT JOIN (
                    SELECT document_id, json_object_agg(tgt_lang, pages) AS translations
                    FROM (SELECT p.document_id, t.tgt_lang, count(DISTINCT p.id) AS pages
                          FROM document_pages p JOIN page_translations t ON t.document_page_id=p.id
                          GROUP BY p.document_id,t.tgt_lang) counts GROUP BY document_id
                ) t ON t.document_id=d.id
                LEFT JOIN (
                    SELECT e.document_id, array_agg(DISTINCT l.reference_lang ORDER BY l.reference_lang)
                           AS catalog_languages
                    FROM catalog_editions e JOIN catalog_language_pairs l
                      ON l.book_id=e.book_id AND l.reading_lang=e.lang GROUP BY e.document_id
                ) c ON c.document_id=d.id ORDER BY d.id DESC
            """)

    @app.get("/api/users/{user}")
    def detail(user: int):
        with engine.connect() as db:
            check_reader(db, user)
            return dict(
                preferences=rows(db, "SELECT * FROM user_preferences WHERE user_id=:user", user=user),
                library=rows(db, """
                    SELECT l.*, d.title, d.src_lang, d.total_pages FROM user_documents l
                    JOIN documents d ON d.id=l.document_id WHERE user_id=:user ORDER BY last_opened_at DESC
                """, user=user),
                progress=rows(db, """
                    SELECT r.*, d.title,d.src_lang,
                        (SELECT count(*) FROM reader_pages WHERE progress_id=r.id) AS visited_pages,
                        (SELECT count(*) FROM reader_pages WHERE progress_id=r.id
                         AND translated_text IS NOT NULL) AS personal_translations
                    FROM document_read_progress r JOIN documents d ON d.id=r.document_id
                    WHERE user_id=:user ORDER BY last_read_at DESC
                """, user=user),
                vocabulary=rows(db, """
                    SELECT g.id,g.document_id,d.title,g.form,g.lemma,g.pos_form,g.gloss,g.ipa_form,
                           g.explanation,g.examples,g.src_sentence,g.tgt_sentence,g.src_lang,g.tgt_lang,g.created_at
                    FROM glossary_items g JOIN documents d ON d.id=g.document_id
                    WHERE user_id=:user ORDER BY g.id DESC
                """, user=user),
            )

    def change(s):
        with engine.begin() as db:
            db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
            check_reader(db, s.user)
            versions, statements, params = plan(db, s)
            payload = json.dumps([s.action, params, versions], sort_keys=True).encode()
            signature = hmac.digest(signing_key, payload, "sha256").hex()
            if isinstance(s, Confirmation):
                if not secrets.compare_digest(s.signature.encode(), signature.encode()):
                    raise HTTPException(409, "Records changed. Refresh and review the deletion again.")
                for statement in statements:
                    db.execute(statement, params)
            return dict(signature=signature, counts={k: len(v) for k, v in versions.items()})

    @app.post("/api/preview")
    def preview(selection: Selection):
        return change(selection)

    @app.post("/api/delete")
    def delete(confirmation: Confirmation):
        return change(confirmation)

    @app.post("/api/stop")
    def stop():
        app.state.server.should_exit = True

    app.mount("/", StaticFiles(directory=Path(__file__).with_name("db_view"), html=True))
    return app


def open_integrated(link):
    request = Path(__file__).with_name(".db-open-" + secrets.token_hex(8))
    pending = request.with_suffix(".tmp")
    try:
        with os.fdopen(os.open(pending, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
            f.write(link)
        pending.rename(request)
        for _ in range(40):
            if not request.exists():
                return
            time.sleep(0.05)
        print("Open the private link in VS Code using Browser: Open Integrated Browser.", flush=True)
    finally:
        pending.unlink(missing_ok=True)
        request.unlink(missing_ok=True)


def launch():
    clerk_ids = production_users()
    with database_connection() as (url, _), socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        address = "127.0.0.1:" + str(sock.getsockname()[1])
        token = secrets.token_urlsafe(32)
        port = url.query.get("port") or url.port or 5432
        label = f"{url.database} · {url.host or 'local socket'}:{port}"
        engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
        app = create_app(engine, address, token, f"Production Clerk · {label}", clerk_ids)
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, proxy_headers=False))

        app.state.server = server
        link = f"http://{address}/#{token}"
        print(f"Private database link (keep secret): {link}", flush=True)
        sock.listen()
        open_integrated(link)
        server.run(sockets=[sock])
