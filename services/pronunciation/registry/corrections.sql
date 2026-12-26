\set ON_ERROR_STOP on
BEGIN;
\ir ../../api/migrations/018_audio_corrections.sql
LOCK TABLE audio_revision_head IN SHARE ROW EXCLUSIVE MODE;
CREATE TEMP TABLE batch(rev text,edition text,inputs jsonb);
\copy batch FROM 'version.csv' CSV
SELECT NOT EXISTS(SELECT FROM audio_revision WHERE revision=(SELECT rev FROM batch)) AS fresh \gset
\if :fresh
INSERT INTO audio_revision(revision,edition_sha,inputs) SELECT rev,decode(edition,'hex'),inputs FROM batch;
CREATE TEMP TABLE panes(book text,page int,lang text,par int,pane text,build text,source text,lo int,hi int);
CREATE TEMP TABLE blocked(book text,page int,lang text,par int,source text,reasons jsonb);
CREATE TEMP TABLE jobs(job bigint,unit bigint,lang text,voice text,kind text,original text,action text,reading text);
CREATE TEMP TABLE rules(book text,page int,lang text,par int,lo int,hi int,mode text,job bigint,body jsonb);
\copy panes FROM 'panes.csv' CSV
\copy blocked FROM 'holds.csv' CSV
\copy jobs FROM 'jobs.csv' CSV
\copy rules FROM 'rules.csv' CSV
INSERT INTO audio_paragraph SELECT rev,p.*,b.reasons FROM batch CROSS JOIN panes p LEFT JOIN blocked b USING(book,page,lang,par,source);
INSERT INTO audio_remedy SELECT rev,j.* FROM jobs j CROSS JOIN batch;
INSERT INTO audio_rule SELECT rev,r.* FROM rules r CROSS JOIN batch;
\endif
INSERT INTO audio_revision_head SELECT decode(edition,'hex'),rev FROM batch
 ON CONFLICT(edition_sha) DO UPDATE SET revision=excluded.revision;
SET LOCAL work_mem = '128MB';
SET LOCAL enable_nestloop = off;
DO $$
DECLARE v text := (SELECT rev FROM batch);
BEGIN
 IF (SELECT count(*) FROM audio_paragraph WHERE revision=v AND holds IS NOT NULL)<>455
 OR (SELECT count(*) FROM audio_occurrence_policy WHERE revision=v)<>7415
 OR (SELECT count(DISTINCT job) FROM audio_occurrence_policy WHERE revision=v)<>149
 OR (SELECT count(DISTINCT job) FROM audio_number_candidate WHERE revision=v)<>83
 OR (SELECT count(*) FROM audio_sentence_overlay WHERE revision=v)<>30359
 OR (SELECT count(*) FROM audio_rule WHERE revision=v AND mode='approved_cut')<>8
 THEN RAISE EXCEPTION 'Frozen edition coverage mismatch'; END IF;
 IF (SELECT count(*) FROM audio_source_repair WHERE revision=v)<>16
 OR EXISTS(SELECT FROM audio_occurrence_policy WHERE revision=v AND next_check='needs_range')
 OR EXISTS(SELECT FROM audio_current_rule r WHERE r.revision=v AND r.mode IN ('word','passage')
 AND NOT EXISTS(SELECT FROM audio_source_span s WHERE s.edition_sha=r.edition_sha
 AND (s.book,s.page,s.lang)=(r.book,r.page,r.lang) AND s.original_unit=(r.body->>'source_unit')::bigint
 AND s.lo<=r.lo AND s.hi>=r.hi))
 THEN RAISE EXCEPTION 'Unmapped repair or occurrence'; END IF;
 IF EXISTS(SELECT FROM audio_current_rule r JOIN audio_paragraph p USING(revision,book,page,lang,par)
 WHERE r.revision=v AND (r.lo<p.lo OR r.hi>p.hi OR r.body->>'source_sha'<>p.source_sha OR
    (r.mode IN ('word','passage') AND ((r.body->'tokens'->>0)::int NOT BETWEEN p.lo AND r.lo
     OR (r.body->'tokens'->>1)::int NOT BETWEEN r.hi AND p.hi))))
 THEN RAISE EXCEPTION 'Span or text drift'; END IF;
 IF EXISTS(SELECT FROM audio_current_rule r LEFT JOIN audio_source s ON
    s.edition_sha=r.edition_sha AND s.campaign='original' AND s.source_job=r.job
    AND s.master_sha=decode(r.body->>'master','hex')
    WHERE r.revision=v AND r.mode='approved_cut' AND s.master_sha IS NULL)
 THEN RAISE EXCEPTION 'Stale listening approval'; END IF;
END $$;
COMMIT;
