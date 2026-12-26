with pages as (select distinct batch,book,lang,voice,page from audio_quality_summary where policy='mfa-only-dual-v2' and mode='sentence' and reason='mfa_neighbor')
select json_build_array(q.recipe,q.manifest,q.decisions->'sentence',s.mapping)
from pages join audio_quality q using(batch,book,lang,voice,page) join audio_current_selection s using(batch,book,lang,voice,page,par)
where q.policy='mfa-only-dual-v2' and (q.decisions->'sentence')::text like '%mfa_neighbor%' order by book,lang,voice,page,par;
