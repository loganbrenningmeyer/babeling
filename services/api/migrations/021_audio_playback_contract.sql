-- Additive staging contract. Requires 016/017. No backfill, approval or pin changes.
-- A reader occurrence is independent of narrator and of the available recordings.
CREATE TABLE IF NOT EXISTS audio_reader_unit (
 unit_sha bytea PRIMARY KEY CHECK(octet_length(unit_sha)=32),
 edition text NOT NULL, build text NOT NULL, book text NOT NULL, lang text NOT NULL,
 page int NOT NULL, pane_sha bytea NOT NULL CHECK(octet_length(pane_sha)=32),
 par int NOT NULL, sentence_id int,
 kind text NOT NULL CHECK(kind IN ('word','sentence','paragraph')),
 lo int NOT NULL CHECK(lo>=0), hi int NOT NULL CHECK(hi>lo),
 text_sha bytea NOT NULL CHECK(octet_length(text_sha)=32),
 CHECK((kind='paragraph')=(sentence_id IS NULL)),
 UNIQUE(edition,build,book,lang,page,pane_sha,par,kind,lo,hi)
);
CREATE UNIQUE INDEX IF NOT EXISTS audio_reader_sentence_id
 ON audio_reader_unit(edition,build,book,lang,page,pane_sha,par,sentence_id)
 WHERE kind='sentence';
CREATE UNIQUE INDEX IF NOT EXISTS audio_reader_paragraph_id
 ON audio_reader_unit(edition,build,book,lang,page,pane_sha,par)
 WHERE kind='paragraph';

-- lookup_sha is the existing audio_take key. One request can produce many takes.
CREATE TABLE IF NOT EXISTS audio_request (
 lookup_sha bytea PRIMARY KEY CHECK(octet_length(lookup_sha)=32),
 lang text NOT NULL, voice text NOT NULL,
 kind text NOT NULL CHECK(kind IN ('word','sentence','passage')),
 requested_text text NOT NULL CHECK(btrim(requested_text)<>''),
 profile jsonb NOT NULL CHECK(jsonb_typeof(profile)='object')
);

-- New versions use a new batch. A sequence uses all sentence plans in this batch.
CREATE TABLE IF NOT EXISTS audio_playback_plan (
 plan_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 batch_sha bytea NOT NULL CHECK(octet_length(batch_sha)=32),
 unit_sha bytea NOT NULL REFERENCES audio_reader_unit,
 voice text NOT NULL,
 mode text NOT NULL CHECK(mode IN ('direct','extract','pieces','sequence')),
 expected_parts int NOT NULL,
 association text NOT NULL DEFAULT 'pending' CHECK(association IN ('pending','verified','failed')),
 gap_after_ms int NOT NULL DEFAULT 0 CHECK(gap_after_ms>=0),
 provenance jsonb NOT NULL CHECK(jsonb_typeof(provenance)='object'),
 CHECK(CASE mode WHEN 'sequence' THEN expected_parts=0 WHEN 'pieces' THEN expected_parts>1
       ELSE expected_parts=1 END),
 UNIQUE(batch_sha,unit_sha,voice)
);

-- Validity belongs to the take. Extraction belongs to a specific occurrence.
CREATE TABLE IF NOT EXISTS audio_take_status (
 lookup_sha bytea, master_sha bytea,
 PRIMARY KEY(lookup_sha,master_sha),
 FOREIGN KEY(lookup_sha,master_sha) REFERENCES audio_take,
 validity text NOT NULL CHECK(validity IN ('pending','valid','failed')),
 policy text NOT NULL, diagnostics jsonb NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS audio_playback_part (
 plan_id bigint REFERENCES audio_playback_plan,
 ordinal int CHECK(ordinal>=0), PRIMARY KEY(plan_id,ordinal),
 lookup_sha bytea NOT NULL REFERENCES audio_request,
 -- Exact origin in audio_source. All four fields are either present or absent.
 edition_sha bytea, campaign text, source_job bigint, master_sha bytea,
 FOREIGN KEY(edition_sha,campaign,source_job,master_sha) REFERENCES audio_source MATCH FULL,
 FOREIGN KEY(lookup_sha,master_sha) REFERENCES audio_take,
 start_sample bigint, end_sample bigint,
 CHECK((start_sample IS NULL AND end_sample IS NULL) OR
       (start_sample IS NOT NULL AND end_sample IS NOT NULL AND master_sha IS NOT NULL
        AND start_sample>=0 AND end_sample>start_sample)),
 extraction text NOT NULL CHECK(extraction IN ('unnecessary','pending','verified','failed')),
 boundary_method text CHECK(boundary_method IN ('whole','pause','midpoint','mixed','manual')),
 boundary_version text, alignment_source text CHECK(alignment_source IN ('mfa','whisper-base','manual','none')),
 word_lo int, word_hi int, token_map jsonb,
 CHECK(extraction<>'verified' OR (start_sample IS NOT NULL AND boundary_version IS NOT NULL
       AND boundary_method IS NOT NULL AND boundary_method<>'whole'
       AND alignment_source IS NOT NULL AND alignment_source<>'none'
       AND word_lo IS NOT NULL AND word_hi IS NOT NULL AND word_lo>=0 AND word_hi>word_lo
       AND token_map IS NOT NULL AND jsonb_typeof(token_map)='array' AND token_map<>'[]'::jsonb)),
 pause_ms int NOT NULL DEFAULT 0 CHECK(pause_ms>=0),
 diagnostics jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS audio_part_lookup ON audio_playback_part(lookup_sha,master_sha);

-- Only complete renders are inserted. Identical content can share an object key.
CREATE TABLE IF NOT EXISTS audio_derivative (
 plan_id bigint REFERENCES audio_playback_plan,
 recipe_sha bytea CHECK(octet_length(recipe_sha)=32),
 asset_sha bytea CHECK(octet_length(asset_sha)=32),
 PRIMARY KEY(plan_id,recipe_sha,asset_sha),
 object_key text NOT NULL CHECK(btrim(object_key)<>''),
 sample_rate int NOT NULL CHECK(sample_rate>0), frames bigint NOT NULL CHECK(frames>0),
 timeline jsonb NOT NULL CHECK(jsonb_typeof(timeline)='array' AND timeline<>'[]'::jsonb)
);
CREATE TABLE IF NOT EXISTS audio_highlights (
 plan_id bigint, recipe_sha bytea, asset_sha bytea,
 PRIMARY KEY(plan_id,recipe_sha,asset_sha),
 FOREIGN KEY(plan_id,recipe_sha,asset_sha) REFERENCES audio_derivative,
 state text NOT NULL CHECK(state IN ('pending','mfa','whisper-base','unavailable')),
 timings jsonb, diagnostics jsonb NOT NULL DEFAULT '{}',
 CHECK(CASE WHEN state IN ('mfa','whisper-base') THEN
     timings IS NOT NULL AND jsonb_typeof(timings)='array' AND timings<>'[]'::jsonb
     ELSE timings IS NULL END)
);

-- Fail closed on incomplete mappings. Timing and historical audit decisions never gate audio.
CREATE OR REPLACE VIEW audio_plan_readiness AS
 SELECT p.plan_id,p.batch_sha,p.unit_sha,p.voice,p.mode,p.gap_after_ms,
 coalesce(p.association='verified' AND p.mode<>'sequence'
 AND (p.mode<>'pieces' OR u.kind='sentence')
 AND (p.mode<>'extract' OR u.kind='sentence')
 AND count(x.ordinal)=p.expected_parts AND min(x.ordinal)=0
 AND max(x.ordinal)=p.expected_parts-1
 AND bool_and(coalesce(
   s.lookup_sha=x.lookup_sha AND t.lang=u.lang AND t.voice=p.voice
   AND q.lang=t.lang AND q.voice=t.voice AND q.kind=t.kind
   AND (u.kind='word')=(t.kind='word') AND v.validity='valid'
   AND x.end_sample<=s.frames
   AND (x.ordinal<p.expected_parts-1 OR x.pause_ms=0)
   AND CASE WHEN p.mode='extract' THEN x.extraction='verified' AND t.kind='passage'
       ELSE x.extraction='unnecessary' AND x.boundary_method='whole'
        AND x.start_sample=0 AND x.end_sample=s.frames END,false)),false) AS audio_ready
 FROM audio_playback_plan p JOIN audio_reader_unit u USING(unit_sha)
 LEFT JOIN audio_playback_part x USING(plan_id)
 LEFT JOIN audio_request q ON q.lookup_sha=x.lookup_sha
 LEFT JOIN audio_source s ON (s.edition_sha,s.campaign,s.source_job,s.master_sha)=
   (x.edition_sha,x.campaign,x.source_job,x.master_sha)
 LEFT JOIN audio_take t ON (t.lookup_sha,t.master_sha)=(x.lookup_sha,x.master_sha)
 LEFT JOIN audio_take_status v ON (v.lookup_sha,v.master_sha)=(x.lookup_sha,x.master_sha)
 GROUP BY p.plan_id,u.kind;

-- Drive from reader sentences, including those with no plan. Never skip a missing member.
CREATE OR REPLACE VIEW audio_sequence_members AS
 SELECT p.plan_id,child.unit_sha AS sentence_sha,child.lo,child.hi,
 c.plan_id AS sentence_plan,c.gap_after_ms,coalesce(c.audio_ready,false) AS audio_ready
 FROM audio_playback_plan p JOIN audio_reader_unit u USING(unit_sha)
 JOIN audio_reader_unit child ON
 (child.edition,child.build,child.book,child.lang,child.page,child.pane_sha,child.par)=
 (u.edition,u.build,u.book,u.lang,u.page,u.pane_sha,u.par)
 LEFT JOIN audio_plan_readiness c ON c.unit_sha=child.unit_sha AND c.batch_sha=p.batch_sha AND c.voice=p.voice
 WHERE p.mode='sequence' AND u.kind='paragraph' AND child.kind='sentence';

CREATE OR REPLACE VIEW audio_playback_readiness AS
 SELECT r.* FROM audio_plan_readiness r WHERE mode<>'sequence'
 UNION ALL
 SELECT p.plan_id,p.batch_sha,p.unit_sha,p.voice,p.mode,p.gap_after_ms,
   p.association='verified' AND NOT EXISTS
    (SELECT 1 FROM audio_playback_part x WHERE x.plan_id=p.plan_id)
   AND coalesce(bool_and(m.audio_ready AND m.lo>=u.lo AND m.hi<=u.hi
         AND (m.prev_hi IS NULL OR m.prev_hi<=m.lo)),false) AS audio_ready
 FROM audio_playback_plan p JOIN audio_reader_unit u USING(unit_sha)
 LEFT JOIN (SELECT *,lag(hi) OVER(PARTITION BY plan_id ORDER BY lo) prev_hi
            FROM audio_sequence_members) m USING(plan_id)
 WHERE p.mode='sequence' GROUP BY p.plan_id,u.lo,u.hi;

-- Render and timing availability are distinct from permission to publish.
CREATE OR REPLACE VIEW audio_playback_assets AS
 SELECT r.*,d.recipe_sha,d.asset_sha,d.object_key,d.sample_rate,d.frames,
        coalesce(h.state,'pending') AS alignment_state,h.timings
 FROM audio_playback_readiness r
 JOIN audio_derivative d USING(plan_id)
 LEFT JOIN audio_highlights h USING(plan_id,recipe_sha,asset_sha)
 WHERE r.audio_ready;
