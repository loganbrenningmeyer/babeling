ALTER TABLE glossary_items ADD COLUMN IF NOT EXISTS review_choices JSON;
ALTER TABLE glossary_items ADD COLUMN IF NOT EXISTS review_due_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS ix_glossary_review_due ON glossary_items (review_due_at)
WHERE review_due_at IS NOT NULL;
