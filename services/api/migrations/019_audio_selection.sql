-- Private B.3 candidates. No approval, release or reader pin.
CREATE TABLE IF NOT EXISTS audio_selection_batch (
 batch text PRIMARY KEY CHECK(length(batch)=64),
 revision text NOT NULL REFERENCES audio_revision,
 imported_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(batch,revision)
);
CREATE TABLE IF NOT EXISTS audio_selection_head (
 revision text PRIMARY KEY, batch text NOT NULL,
 FOREIGN KEY(batch,revision) REFERENCES audio_selection_batch(batch,revision)
);
CREATE TABLE IF NOT EXISTS audio_selection (
 batch text, revision text NOT NULL, book text, lang text, voice text, page int, par int,
 mapping json NOT NULL, counts jsonb NOT NULL,
 PRIMARY KEY(batch,book,lang,voice,page,par),
 FOREIGN KEY(batch,revision) REFERENCES audio_selection_batch(batch,revision),
 FOREIGN KEY(revision,book,page,lang,par) REFERENCES audio_paragraph
);
CREATE OR REPLACE VIEW audio_current_selection AS
 SELECT s.* FROM audio_selection s JOIN audio_selection_head USING(batch,revision)
 JOIN audio_revision_head USING(revision);
CREATE OR REPLACE VIEW audio_selection_coverage AS
 SELECT batch,book,lang,voice,page,split_part(key,'.',1) AS mode,
 split_part(key,'.',2) AS state,sum(value::int) AS requests
 FROM audio_current_selection CROSS JOIN LATERAL jsonb_each_text(counts)
 GROUP BY batch,book,lang,voice,page,key;
