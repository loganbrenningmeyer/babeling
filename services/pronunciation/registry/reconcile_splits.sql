BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT json_build_array('batch',batch,count(*)) FROM audio_current_selection GROUP BY batch;
SELECT json_build_array('span',book,page,lang,lo,hi,original_unit,sentence_ids) FROM audio_source_span JOIN audio_revision_head USING(edition_sha);
SELECT json_build_array('rule',book,page,lang,par,body) FROM audio_current_rule WHERE mode='sentence';
SELECT json_build_array('take',s.campaign,s.source_job,t.voice,t.lang,s.source_unit,s.requested_text,encode(s.master_sha,'hex'),s.sentence_provenance->'occurrences')
FROM audio_source s JOIN audio_take t USING(lookup_sha,master_sha) JOIN audio_revision_head h ON h.edition_sha=s.edition_sha WHERE t.kind!='word';
SELECT json_build_array('row',book,page,lang,par,voice,mapping->'sentences') FROM audio_current_selection;
COMMIT;
