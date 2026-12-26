\set ON_ERROR_STOP on
BEGIN;
\ir ../../api/migrations/016_audio_registry.sql
\ir ../../api/migrations/017_audio_sources.sql
CREATE TEMP TABLE incoming(
  lookup_sha bytea, master_sha bytea, edition_sha bytea, job bigint, voice text,
  lang text, kind text, bytes bigint, campaign text, unit bigint, requested text,
  frames bigint, attempt integer, image text, provenance jsonb
) ON COMMIT DROP;
\copy incoming FROM 'receipts.csv' WITH (FORMAT csv)
CREATE TEMP TABLE locations(book text,page integer,lang text,lo integer,hi integer,sent jsonb,unit bigint) ON COMMIT DROP;
\copy locations FROM 'spans.csv' WITH (FORMAT csv)
SET LOCAL work_mem = '128MB';
ANALYZE incoming;
INSERT INTO audio_take(lookup_sha,master_sha,run_sha,source_job,voice,lang,kind,byte_count)
SELECT lookup_sha,master_sha,edition_sha,job,voice,lang,kind,bytes FROM incoming
ON CONFLICT DO NOTHING;
INSERT INTO audio_source(edition_sha,campaign,source_job,source_unit,lookup_sha,master_sha,requested_text,frames,sample_rate,attempt,image,sentence_provenance)
SELECT edition_sha,campaign,job,unit,lookup_sha,master_sha,requested,frames,24000,attempt,image,provenance FROM incoming
ON CONFLICT DO NOTHING;
INSERT INTO audio_source_span(edition_sha,book,page,lang,lo,hi,sentence_ids,original_unit)
SELECT (SELECT edition_sha FROM incoming LIMIT 1),book,page,lang,lo,hi,sent,unit FROM locations
ON CONFLICT DO NOTHING;
-- Never accept a conflicting replay or silently drop a source.
DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM incoming i
    LEFT JOIN audio_take t USING(lookup_sha,master_sha)
    LEFT JOIN audio_source s ON (i.edition_sha,i.campaign,i.job,i.master_sha) =
        (s.edition_sha,s.campaign,s.source_job,s.master_sha)
    WHERE (t.run_sha,t.source_job,t.voice,t.lang,t.kind,t.byte_count,s.lookup_sha,s.source_unit,
      s.requested_text,s.frames,s.sample_rate,s.attempt,s.image,s.sentence_provenance)
    IS DISTINCT FROM (i.edition_sha,i.job,i.voice,i.lang,i.kind,i.bytes,i.lookup_sha,i.unit,
      i.requested,i.frames,24000,i.attempt,i.image,i.provenance)
  ) THEN RAISE EXCEPTION 'Receipt mismatch'; END IF;
  IF EXISTS (
    SELECT 1 FROM locations l LEFT JOIN audio_source_span s
      ON s.edition_sha=(SELECT edition_sha FROM incoming LIMIT 1)
      AND (s.book,s.page,s.lang,s.lo)=(l.book,l.page,l.lang,l.lo)
    WHERE (s.hi,s.sentence_ids,s.original_unit) IS DISTINCT FROM (l.hi,l.sent,l.unit)
  ) THEN RAISE EXCEPTION 'Span mismatch'; END IF;
END $$;
COMMIT;
