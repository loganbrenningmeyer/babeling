SELECT action,count(DISTINCT job) jobs,count(*) occurrences,
 count(*) FILTER(WHERE holds IS NOT NULL) held_occurrences
 FROM audio_occurrence_policy GROUP BY action ORDER BY jobs DESC;
SELECT count(*) AS matching_numerals FROM audio_number_candidate;
SELECT mode,count(*) FROM audio_current_rule GROUP BY mode ORDER BY mode;
SELECT reason,count(*) FROM audio_source_repair GROUP BY reason;
SELECT status,count(*) FROM audio_alignment_status GROUP BY status;
SELECT job,lo,hi,sample_range,postprocess FROM audio_alignment_status
 WHERE review='split_approved' ORDER BY job,lo;
