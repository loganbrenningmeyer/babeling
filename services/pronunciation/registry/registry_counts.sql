SELECT s.campaign,t.kind,count(*) recordings, count(distinct s.master_sha) unique_masters,
       sum(t.byte_count) bytes, round(sum(s.frames::numeric/s.sample_rate)/3600,2) hours
FROM audio_source s JOIN audio_take t USING (lookup_sha,master_sha)
GROUP BY 1,2 ORDER BY 1,2;
SELECT (SELECT count(*) FROM audio_take) takes,
       (SELECT count(*) FROM audio_source_span) original_spans,
       (SELECT sum(jsonb_array_length(sentence_provenance->'occurrences')) FROM audio_source WHERE campaign='sentence-v1') replacements,
       (SELECT count(*) FROM audio_choice) choices,
       (SELECT count(*) FROM audio_release) releases,
       (SELECT count(*) FROM audio_pin) pins;
SELECT count(*) AS overlapping_job_numbers_preserved FROM audio_source a
JOIN audio_source b USING (edition_sha,source_job)
WHERE a.campaign='original' AND b.campaign='sentence-v1';
