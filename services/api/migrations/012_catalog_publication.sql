-- A null hold_reason means available. Use catalog_set_hold for transitions.
CREATE TABLE IF NOT EXISTS catalog_publication (
  book_id text PRIMARY KEY REFERENCES catalog_books(book_id),
  source_family text,
  source_urls text[] NOT NULL DEFAULT '{}',
  rights_note text,
  hold_reason text CHECK (length(trim(hold_reason)) > 0),
  held_pairs jsonb NOT NULL DEFAULT '[]',
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS catalog_reading_view (
  document_id bigint PRIMARY KEY REFERENCES documents(id),
  build_signature text NOT NULL,
  revision text NOT NULL,
  layout jsonb NOT NULL
);
-- Keep browse and public page access in sync even with pre-migration clients.
CREATE OR REPLACE FUNCTION catalog_set_hold(target text, reason text)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE state catalog_publication%ROWTYPE;
BEGIN
  PERFORM 1 FROM catalog_books WHERE book_id=target FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Unknown book %',target; END IF;
  INSERT INTO catalog_publication(book_id) VALUES(target) ON CONFLICT DO NOTHING;
  SELECT * INTO STRICT state FROM catalog_publication WHERE book_id=target FOR UPDATE;
  IF reason IS NOT NULL THEN
    WITH parked AS (
      DELETE FROM catalog_language_pairs WHERE book_id=target
      RETURNING reading_lang,reference_lang
    )
    UPDATE catalog_publication SET hold_reason=reason, updated_at=now(),
      held_pairs=held_pairs || coalesce((SELECT jsonb_agg(to_jsonb(p)) FROM parked p),'[]'::jsonb)
    WHERE book_id=target;
  ELSIF state.hold_reason IS NOT NULL THEN
    UPDATE catalog_publication SET hold_reason=NULL WHERE book_id=target;
    INSERT INTO catalog_language_pairs(book_id,reading_lang,reference_lang)
      SELECT target,p.reading_lang,p.reference_lang
      FROM jsonb_to_recordset(state.held_pairs) AS p(reading_lang text,reference_lang text)
      ON CONFLICT DO NOTHING;
    UPDATE catalog_publication SET hold_reason=NULL, held_pairs='[]', updated_at=now()
    WHERE book_id=target;
  END IF;
END $$;
ALTER TABLE catalog_publication ADD COLUMN IF NOT EXISTS edition_notes jsonb NOT NULL DEFAULT '{}';
-- Preserve holds across bulk publisher jobs, including COPY.
CREATE OR REPLACE FUNCTION catalog_guard_hold() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT FROM catalog_publication WHERE book_id=NEW.book_id AND hold_reason IS NOT NULL) THEN
    RAISE EXCEPTION 'Catalog book % is on hold', NEW.book_id;
  END IF;
  RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER catalog_check_hold BEFORE INSERT OR UPDATE ON catalog_language_pairs
  FOR EACH ROW EXECUTE FUNCTION catalog_guard_hold();
