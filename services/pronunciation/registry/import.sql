-- Run in psql with the export on stdin via pstdin.
\set ON_ERROR_STOP on
BEGIN;
CREATE TEMP TABLE receipts (lookup text, master text, run text, job bigint,
    voice text, lang text, kind text, bytes bigint) ON COMMIT DROP;
\copy receipts FROM pstdin WITH (FORMAT csv)
INSERT INTO audio_take
SELECT decode(lookup,'hex'),decode(master,'hex'),decode(run,'hex'),job,voice,lang,kind,bytes
FROM receipts ON CONFLICT (lookup_sha,master_sha) DO NOTHING;
COMMIT;
