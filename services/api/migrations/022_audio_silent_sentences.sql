-- A punctuation-only reader sentence has nothing to record. A 'silent' plan says so,
-- so that its paragraph does not wait for audio. It never makes anything playable by itself.
ALTER TABLE audio_playback_plan DROP CONSTRAINT IF EXISTS audio_playback_plan_mode_check;
ALTER TABLE audio_playback_plan ADD CONSTRAINT audio_playback_plan_mode_check
 CHECK(mode IN ('direct','extract','pieces','sequence','silent'));
ALTER TABLE audio_playback_plan DROP CONSTRAINT IF EXISTS audio_playback_plan_check;
ALTER TABLE audio_playback_plan ADD CONSTRAINT audio_playback_plan_check
 CHECK(CASE mode WHEN 'sequence' THEN expected_parts=0 WHEN 'silent' THEN expected_parts=0
       WHEN 'pieces' THEN expected_parts>1 ELSE expected_parts=1 END);

-- Silent members stay listed, with no audio to fetch. Consumers skip them.
CREATE OR REPLACE VIEW audio_sequence_members AS
 SELECT p.plan_id,child.unit_sha AS sentence_sha,child.lo,child.hi,
 c.plan_id AS sentence_plan,c.gap_after_ms,
 coalesce(c.audio_ready,false) OR coalesce(quiet.ok,false) AS audio_ready,
 coalesce(quiet.ok,false) AS silent
 FROM audio_playback_plan p JOIN audio_reader_unit u USING(unit_sha)
 JOIN audio_reader_unit child ON
 (child.edition,child.build,child.book,child.lang,child.page,child.pane_sha,child.par)=
 (u.edition,u.build,u.book,u.lang,u.page,u.pane_sha,u.par)
 LEFT JOIN audio_plan_readiness c ON c.unit_sha=child.unit_sha AND c.batch_sha=p.batch_sha AND c.voice=p.voice
 LEFT JOIN LATERAL (SELECT s.association='verified' AND NOT EXISTS
   (SELECT 1 FROM audio_playback_part x WHERE x.plan_id=s.plan_id) AS ok
   FROM audio_playback_plan s WHERE s.plan_id=c.plan_id AND s.mode='silent') quiet ON true
 WHERE p.mode='sequence' AND u.kind='paragraph' AND child.kind='sentence';

CREATE OR REPLACE VIEW audio_playback_readiness AS
 SELECT r.* FROM audio_plan_readiness r WHERE mode<>'sequence'
 UNION ALL
 SELECT p.plan_id,p.batch_sha,p.unit_sha,p.voice,p.mode,p.gap_after_ms,
   p.association='verified' AND NOT EXISTS
    (SELECT 1 FROM audio_playback_part x WHERE x.plan_id=p.plan_id)
   AND coalesce(bool_and(m.audio_ready AND m.lo>=u.lo AND m.hi<=u.hi
         AND (m.prev_hi IS NULL OR m.prev_hi<=m.lo)) AND bool_or(NOT m.silent),false) AS audio_ready
 FROM audio_playback_plan p JOIN audio_reader_unit u USING(unit_sha)
 LEFT JOIN (SELECT *,lag(hi) OVER(PARTITION BY plan_id ORDER BY lo) prev_hi
            FROM audio_sequence_members) m USING(plan_id)
 WHERE p.mode='sequence' GROUP BY p.plan_id,u.lo,u.hi;
