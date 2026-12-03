BEGIN;

ALTER TABLE document_read_progress ADD COLUMN translation_edition text;

CREATE TABLE reader_pages (
    progress_id bigint NOT NULL REFERENCES document_read_progress(id) ON DELETE CASCADE,
    page_id bigint NOT NULL REFERENCES document_pages(id) ON DELETE CASCADE,
    edition text,
    translated_text text,
    alignment_data jsonb,
    PRIMARY KEY (progress_id, page_id)
);

-- Older accounts only have an exact record of their last page in each language.
INSERT INTO reader_pages (progress_id, page_id)
SELECT r.id, p.id FROM document_read_progress r
JOIN document_pages p ON p.document_id = r.document_id AND p.page_number = r.current_page_number;
COMMIT;
