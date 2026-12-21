-- Keep full evidence internally. Only factual credit links and unbranded
-- editorial material belong in the independent reader edition.
ALTER TABLE catalog_publication
    ADD COLUMN IF NOT EXISTS source_notices jsonb NOT NULL DEFAULT '{}';

UPDATE catalog_publication
SET source_notices = source_notices || (SELECT coalesce(jsonb_object_agg(key, value), '{}'::jsonb)
    FROM jsonb_each(edition_notes) WHERE key IN ('PG license','PG header','PG end')),
    edition_notes = edition_notes - ARRAY['PG license','PG header','PG end'],
    updated_at = now()
WHERE source_family='Project Gutenberg' AND edition_notes ?| ARRAY['PG license','PG header','PG end'];

UPDATE catalog_reading_view v SET layout = layout - 'notice'
FROM catalog_editions e JOIN catalog_publication p USING(book_id)
WHERE v.document_id=e.document_id AND p.source_family='Project Gutenberg' AND layout ? 'notice';
