-- Catalog translations and images may have their reviewed payload on the catalog server.
-- Existing personal uploads and previously published editions keep their local payload.
ALTER TABLE page_translations ADD COLUMN IF NOT EXISTS catalog_payload_id bigint;
ALTER TABLE document_images ADD COLUMN IF NOT EXISTS catalog_payload_id bigint;
CREATE TABLE IF NOT EXISTS catalog_previous_editions (
    document_id bigint PRIMARY KEY REFERENCES documents(id),
    book_id text NOT NULL REFERENCES catalog_books(book_id),
    lang text NOT NULL
);
ALTER TABLE catalog_books ADD COLUMN IF NOT EXISTS catalog_release text;
