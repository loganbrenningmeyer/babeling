"""Use a disposable PostgreSQL URL. All writes target connection-local temporary tables."""

from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import sys
import unittest

from PIL import Image
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from database_viewer import create_app


@unittest.skipUnless(os.getenv("BABELING_TEST_DATABASE_URL"), "Requires disposable Postgres")
class ViewerTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine(os.environ["BABELING_TEST_DATABASE_URL"], poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        self.engine = engine
        with engine.begin() as db:
            db.execute(text("""
                SET search_path TO pg_temp;
                CREATE TEMP TABLE glossary_items(id int, user_id int, src_lang text);
                CREATE TEMP TABLE user_documents(id int, user_id int, document_id int);
                CREATE TEMP TABLE document_read_progress(id int PRIMARY KEY, user_id int, document_id int);
                CREATE TEMP TABLE reader_pages(page_id int, progress_id int
                    REFERENCES document_read_progress ON DELETE CASCADE);
                INSERT INTO glossary_items VALUES (1,1,'fr'), (2,1,'es'), (3,2,'fr');
                INSERT INTO user_documents VALUES (10,1,5), (11,2,5);
                INSERT INTO document_read_progress VALUES (20,1,5), (21,2,5);
                INSERT INTO reader_pages VALUES (40,20), (40,21);
            """))
        self.client = TestClient(create_app(engine, "testserver", "key", "test"))
        self.client.headers["Authorization"] = "Bearer key"

    def preview(self, **scope):
        response = self.client.post("/api/preview", json=scope)
        self.assertEqual(response.status_code, 200)
        return dict(scope, signature=response.json()["signature"])

    def ids(self, table):
        with self.engine.connect() as db:
            return list(db.scalars(text(f"SELECT id FROM {table} ORDER BY id")))

    def test_catalog_cover_upload(self):
        with self.engine.begin() as db:
            db.execute(text("""
                CREATE TEMP TABLE catalog_books(book_id text PRIMARY KEY, title text, author text, original_lang text);
                CREATE TEMP TABLE catalog_editions(book_id text, lang text, document_id int, display_title text);
                CREATE TEMP TABLE editorial_covers(id text PRIMARY KEY, data bytea);
                CREATE TEMP TABLE documents(id int, editorial_cover_id text, cover_image_id int);
                CREATE TEMP TABLE document_images(id int, document_id int, data bytea);
                INSERT INTO catalog_books VALUES ('book', 'Book', 'Author', 'en'), ('other', 'Other', 'Author', 'en');
                INSERT INTO catalog_editions VALUES ('book','en',1,'Book'), ('book','fr',2,'Livre'),
                                                    ('other','en',3,'Other');
                INSERT INTO editorial_covers VALUES ('old', 'original');
                INSERT INTO documents VALUES (1,'old',null), (2,'old',null), (3,'old',null);
            """))
        book = self.client.get("/api/catalog").json()[0]
        self.assertEqual(book["languages"], ["en", "fr"])
        path = "/api/catalog/book/cover"
        self.assertEqual(self.client.get(path).content, b"original")
        url = path + "?version=" + book["version"]

        def upload(data, target=url):
            return self.client.post(target, content=data, headers={"Content-Type": "application/octet-stream"})

        self.assertEqual(upload(b"invalid").status_code, 422)
        image = BytesIO()
        Image.new("RGB", (1800, 2700), "red").save(image, "PNG")
        data = image.getvalue()
        self.assertEqual(upload(data, url.replace("/book/", "/unknown/")).status_code, 404)
        result = upload(data)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(upload(data).status_code, 409)
        saved = self.client.get(path).content
        with Image.open(BytesIO(saved)) as cover:
            self.assertEqual((cover.format, cover.size), ("WEBP", (1600, 2400)))
        self.assertEqual(self.client.get("/api/catalog").json()[0]["version"], result.json()["version"])
        digest = sha256(saved).hexdigest()
        with self.engine.connect() as db:
            ids = list(db.scalars(text("SELECT editorial_cover_id FROM documents ORDER BY id")))
            self.assertEqual(ids, [digest, digest, "old"])

    def test_viewer_access(self):
        for headers in ({"Authorization": ""}, {"Host": "elsewhere"}, {"Origin": "https://example.org"}):
            self.assertEqual(self.client.get("/api/accounts", headers=headers).status_code, 403)

    def test_changed_scope_or_records_require_new_preview(self):
        body = self.preview(user=1, action="vocabulary", language="fr")
        self.assertEqual(self.client.post("/api/delete", json=dict(body, language=None)).status_code, 409)
        with self.engine.begin() as db:
            db.execute(text("INSERT INTO glossary_items VALUES (4,1,'fr')"))
        self.assertEqual(self.client.post("/api/delete", json=body).status_code, 409)
        self.assertEqual(self.ids("glossary_items"), [1, 2, 3, 4])
        body = self.preview(user=1, action="vocabulary", language="fr")
        self.assertEqual(self.client.post("/api/delete", json=body).status_code, 200)
        self.assertEqual(self.ids("glossary_items"), [2, 3])
        body = self.preview(user=1, action="vocabulary")
        self.assertEqual(self.client.post("/api/delete", json=body).status_code, 200)
        self.assertEqual(self.ids("glossary_items"), [3])

    def test_library_removal_preserves_words_and_other_reader(self):
        body = self.preview(user=1, action="library", item=10)
        self.assertEqual(self.client.post("/api/delete", json=body).status_code, 200)
        self.assertEqual(self.ids("glossary_items"), [1, 2, 3])
        self.assertEqual(self.ids("user_documents"), [11])
        self.assertEqual(self.ids("document_read_progress"), [21])
        with self.engine.connect() as db:
            self.assertEqual(list(db.scalars(text("SELECT progress_id FROM reader_pages"))), [21])


class ClerkScopeTests(unittest.TestCase):
    def test_development_reader_is_hidden_and_protected(self):
        engine = create_engine("sqlite://", poolclass=StaticPool,
                               connect_args={"check_same_thread": False})
        self.addCleanup(engine.dispose)
        with engine.begin() as db:
            for statement in (
                "CREATE TABLE app_users(id, clerk_user_id, created_at, last_seen_at)",
                "INSERT INTO app_users VALUES (1,'live',NULL,NULL),(2,'dev',NULL,NULL)",
                "CREATE TABLE user_preferences(user_id, preferred_src_lang, preferred_tgt_lang)",
                "CREATE TABLE user_documents(user_id)",
                "CREATE TABLE glossary_items(user_id)",
            ):
                db.execute(text(statement))
        # SQLite lacks the PostgreSQL isolation statement used by change().
        @event.listens_for(engine, "before_cursor_execute", retval=True)
        def isolation(conn, cursor, statement, parameters, context, executemany):
            if statement == "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ":
                return "SELECT 1", parameters
            return statement, parameters

        client = TestClient(create_app(engine, "testserver", "key", "test", {"live"}))
        client.headers["Authorization"] = "Bearer key"
        users = client.get("/api/accounts").json()["users"]
        self.assertEqual([u["id"] for u in users], [1])
        self.assertEqual(client.get("/api/users/2").status_code, 404)
        selection = {"user": 2, "action": "account"}
        self.assertEqual(client.post("/api/preview", json=selection).status_code, 404)
        selection["signature"] = "fake"
        self.assertEqual(client.post("/api/delete", json=selection).status_code, 404)
