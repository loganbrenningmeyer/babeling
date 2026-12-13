-- One row per occurrence. A shared opaque ID groups contexts without tying
-- the lifetime of a meaning to any one document or dictionary build.
BEGIN;
SET LOCAL lock_timeout = '4s';
ALTER TABLE glossary_items ADD COLUMN IF NOT EXISTS meaning_id text;
ALTER TABLE glossary_items ADD COLUMN IF NOT EXISTS sense_key text;
-- Older saves have no dictionary IDs. Only coalesce identical definitions
-- in the same language pair. Leave incomplete entries independent.
WITH seeds AS MATERIALIZED (
    SELECT *, gen_random_uuid()::text AS seed FROM glossary_items WHERE meaning_id IS NULL
), legacy AS (
    SELECT id, first_value(seed) OVER (
        PARTITION BY user_id, tgt_lang, src_lang, lemma, pos_lemma, gloss
        ORDER BY id
    ) AS grouping_id
    FROM seeds
    WHERE btrim(lemma) <> '' AND btrim(pos_lemma) <> '' AND btrim(gloss) <> ''
)
UPDATE glossary_items g SET meaning_id = legacy.grouping_id FROM legacy WHERE g.id = legacy.id;
UPDATE glossary_items SET meaning_id = gen_random_uuid()::text WHERE meaning_id IS NULL;
ALTER TABLE glossary_items ALTER COLUMN meaning_id SET DEFAULT gen_random_uuid()::text;
ALTER TABLE glossary_items ALTER COLUMN meaning_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_glossary_meaning_lookup ON glossary_items(user_id, tgt_lang, pos_lemma);
COMMIT;
