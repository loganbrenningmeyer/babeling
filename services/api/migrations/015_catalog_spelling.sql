-- Empty until the reviewed edition is published. Originals remain immutable.
CREATE TABLE IF NOT EXISTS catalog_spelling (
    page_id bigint PRIMARY KEY REFERENCES document_pages(id) ON DELETE CASCADE,
    release_sha text NOT NULL,
    pane_sha text NOT NULL,
    layout jsonb NOT NULL,
    edits jsonb NOT NULL CHECK (jsonb_typeof(edits) = 'array' AND jsonb_array_length(edits) > 0)
);
