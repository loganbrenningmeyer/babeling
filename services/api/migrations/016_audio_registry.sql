-- Staging a take does not approve it. A choice requires an explicitly reviewed take.
CREATE TABLE IF NOT EXISTS audio_take (
    lookup_sha bytea NOT NULL CHECK (octet_length(lookup_sha)=32),
    master_sha bytea NOT NULL CHECK (octet_length(master_sha)=32),
    run_sha bytea NOT NULL CHECK (octet_length(run_sha)=32),
    source_job bigint NOT NULL,
    voice text NOT NULL,
    lang text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('word','passage','sentence')),
    byte_count bigint NOT NULL CHECK (byte_count>0),
    PRIMARY KEY (lookup_sha,master_sha)
);
CREATE TABLE IF NOT EXISTS audio_choice (
    lookup_sha bytea PRIMARY KEY,
    master_sha bytea NOT NULL,
    approved_by text NOT NULL CHECK (length(trim(approved_by))>0),
    approved_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (lookup_sha,master_sha) REFERENCES audio_take(lookup_sha,master_sha)
);
CREATE TABLE IF NOT EXISTS audio_release (
    manifest_sha bytea PRIMARY KEY CHECK (octet_length(manifest_sha)=32),
    recipe_sha bytea NOT NULL CHECK (octet_length(recipe_sha)=32),
    book text NOT NULL, edition text NOT NULL, build text NOT NULL,
    lang text NOT NULL, voice text NOT NULL,
    UNIQUE(book,edition,build,lang,voice,manifest_sha)
);
CREATE TABLE IF NOT EXISTS audio_pin (
    book text, edition text, build text, lang text, voice text,
    manifest_sha bytea NOT NULL, previous_sha bytea,
    PRIMARY KEY(book,edition,build,lang,voice),
    FOREIGN KEY(book,edition,build,lang,voice,manifest_sha)
      REFERENCES audio_release(book,edition,build,lang,voice,manifest_sha),
    FOREIGN KEY(book,edition,build,lang,voice,previous_sha)
      REFERENCES audio_release(book,edition,build,lang,voice,manifest_sha)
);
