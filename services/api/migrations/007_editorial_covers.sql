BEGIN;

CREATE TABLE editorial_covers (
    id VARCHAR(64) PRIMARY KEY,
    data BYTEA NOT NULL
);

ALTER TABLE documents ADD COLUMN editorial_cover_id VARCHAR(64)
    REFERENCES editorial_covers(id) ON DELETE SET NULL;

COMMIT;
