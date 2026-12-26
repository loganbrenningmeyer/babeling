-- Private preparation layer. A version can be activated locally without a release.
CREATE TABLE IF NOT EXISTS audio_revision (
 revision text PRIMARY KEY CHECK(length(revision)=64), edition_sha bytea NOT NULL,
 inputs jsonb NOT NULL, applied_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(edition_sha,revision)
);
CREATE TABLE IF NOT EXISTS audio_revision_head (
 edition_sha bytea PRIMARY KEY, revision text NOT NULL,
 FOREIGN KEY(edition_sha,revision) REFERENCES audio_revision(edition_sha,revision)
);
CREATE TABLE IF NOT EXISTS audio_paragraph (
 revision text REFERENCES audio_revision, book text, page int, lang text, par int,
 pane_sha text NOT NULL, build text NOT NULL, source_sha text NOT NULL,
 lo int NOT NULL, hi int NOT NULL CHECK (hi>lo), holds jsonb,
 PRIMARY KEY(revision,book,page,lang,par)
);
CREATE TABLE IF NOT EXISTS audio_remedy (
 revision text REFERENCES audio_revision, job bigint, unit bigint NOT NULL,
 lang text NOT NULL, voice text NOT NULL, kind text NOT NULL, original text NOT NULL,
 action text NOT NULL CHECK(action IN ('number','group','expand','recover','context_only','excluded')),
 reading text, PRIMARY KEY(revision,job),
 CHECK(action <> 'number' OR reading IS NOT NULL)
);
CREATE TABLE IF NOT EXISTS audio_rule (
 revision text NOT NULL, book text NOT NULL, page int NOT NULL, lang text NOT NULL, par int NOT NULL,
 lo int NOT NULL, hi int NOT NULL CHECK (hi>lo),
 mode text NOT NULL CHECK(mode IN ('word','passage','sentence','edit','word_owner','word_gap','source_review','approved_cut','acoustic')),
 job bigint, body jsonb NOT NULL,
 FOREIGN KEY(revision,book,page,lang,par) REFERENCES audio_paragraph
);
CREATE INDEX IF NOT EXISTS audio_rule_location ON audio_rule(revision,book,page,lang,par,mode,lo);
CREATE INDEX IF NOT EXISTS audio_rule_by_mode ON audio_rule(revision,mode,job);
CREATE OR REPLACE VIEW audio_current_rule AS
 SELECT h.edition_sha,p.pane_sha,p.build,p.source_sha,p.holds,r.*
 FROM audio_revision_head h JOIN audio_rule r USING(revision)
 JOIN audio_paragraph p USING(revision,book,page,lang,par);

-- A grouped selection redirects every hit to the whole expression. Reading
-- expansions are proposals until reviewed. A suppressed word never hides narration.
CREATE OR REPLACE VIEW audio_occurrence_policy AS
 SELECT r.edition_sha,r.revision,r.build,r.pane_sha,r.book,r.page,r.lang,r.par,
 r.lo AS hit_lo,r.hi AS hit_hi,(r.body->'tokens'->>0)::int AS lo,
 (r.body->'tokens'->>1)::int AS hi,r.body->'hit_chars' AS hit_chars,
 d.voice,d.kind,d.job,d.original,d.action,d.reading,r.body->>'expression' AS expression,
 r.body->>'suggested_reading' AS suggested_reading,r.body->>'status' AS next_check,
 d.kind='word' AND d.action IN ('context_only','group','excluded') AS suppress_isolated,
 r.holds
 FROM audio_current_rule r JOIN audio_remedy d USING(revision,job,lang)
 WHERE r.mode IN ('word','passage');

CREATE OR REPLACE VIEW audio_number_candidate AS
 SELECT d.revision,d.job,d.voice,d.lang,d.reading,s.source_job,s.lookup_sha,s.master_sha
 FROM audio_revision_head h JOIN audio_remedy d USING(revision)
 JOIN audio_take t ON t.kind='word' AND t.lang=d.lang AND t.voice=d.voice
 JOIN audio_source s ON s.edition_sha=h.edition_sha AND s.campaign='original'
 AND s.lookup_sha=t.lookup_sha AND s.master_sha=t.master_sha AND s.requested_text=d.reading
 WHERE d.action='number';

CREATE OR REPLACE VIEW audio_sentence_overlay AS
 SELECT r.edition_sha,r.revision,r.build,r.pane_sha,r.book,r.page,r.lang,r.par,r.lo,r.hi,
 r.body->>'text' AS spoken_text, r.body->'units' AS original_units,
 r.body->'atomic_tokens' AS shared_range, r.body->>'action' AS next_check,
 (r.body->>'edited')::boolean AS edited,(r.body->>'changed')::boolean AS regrouped
 FROM audio_current_rule r WHERE mode='sentence' AND holds IS NULL;

-- One corrected pronunciation request across one or more original fragments.
-- Preserve paragraph holds for adjacent selections and require a block check.
CREATE OR REPLACE VIEW audio_source_repair AS
 SELECT edition_sha,revision,book,page,lang,build,pane_sha,
 body->>'reason' AS reason,body->>'text' AS spoken_text,
 body->'parts' AS original_fragments,body->'ids' AS candidate_ids,
 true AS verify_neighbors
 FROM audio_current_rule WHERE mode='source_review' AND body->>'part'='0';

CREATE OR REPLACE VIEW audio_alignment_status AS
 SELECT r.revision,r.book,r.page,r.lang,r.par,r.lo,r.hi,r.job,r.body->>'voice' AS voice,
 CASE WHEN r.body->>'action'='wait' AND s.master_sha IS NOT NULL THEN 'alignment_due'
      WHEN r.body->>'action'='wait' THEN 'await_receipt'
      WHEN s.master_sha IS NULL OR encode(s.master_sha,'hex') IS DISTINCT FROM r.body->>'master' THEN 'receipt_hold'
      ELSE r.body->>'action' END AS status,
 r.body->>'timeline' AS timeline,r.body->'range' AS sample_range,
 r.body->'word_starts' AS word_starts,r.body->>'postprocess' AS postprocess,
 r.body->>'human_review' AS review
 FROM audio_current_rule r LEFT JOIN audio_source s ON s.edition_sha=r.edition_sha
 AND s.campaign='original' AND s.source_job=r.job
 WHERE r.mode='acoustic';
