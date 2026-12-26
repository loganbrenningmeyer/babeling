-- A source receipt is evidence, never an approval. Both queues use the same
-- edition signature and can have the same numeric job and unit identifiers.
CREATE TABLE IF NOT EXISTS audio_source (
    edition_sha bytea NOT NULL CHECK (octet_length(edition_sha)=32),
    campaign text NOT NULL,
    source_job bigint NOT NULL,
    source_unit bigint NOT NULL,
    lookup_sha bytea NOT NULL,
    master_sha bytea NOT NULL,
    requested_text text NOT NULL,
    frames bigint NOT NULL CHECK (frames>0),
    sample_rate integer NOT NULL CHECK (sample_rate>0),
    attempt integer NOT NULL,
    image text NOT NULL,
    sentence_provenance jsonb,
    PRIMARY KEY (edition_sha,campaign,source_job,master_sha),
    FOREIGN KEY (lookup_sha,master_sha) REFERENCES audio_take(lookup_sha,master_sha),
    CHECK (campaign <> 'sentence-v1' OR sentence_provenance IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS audio_source_unit ON audio_source(edition_sha,campaign,source_unit);
CREATE INDEX IF NOT EXISTS audio_source_master ON audio_source(master_sha);
CREATE TABLE IF NOT EXISTS audio_source_span (
    edition_sha bytea NOT NULL CHECK (octet_length(edition_sha)=32),
    book text NOT NULL,
    page integer NOT NULL,
    lang text NOT NULL,
    lo integer NOT NULL,
    hi integer NOT NULL CHECK (hi>lo),
    sentence_ids jsonb NOT NULL,
    original_unit bigint NOT NULL,
    PRIMARY KEY (edition_sha,book,page,lang,lo)
);
