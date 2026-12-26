-- Private quality assessment, never a release authorization.
CREATE TABLE IF NOT EXISTS audio_quality (
 batch text,book text,lang text,voice text,page integer,par integer,
 policy text NOT NULL,recipe text NOT NULL,manifest text NOT NULL,
 decisions jsonb NOT NULL,counts jsonb NOT NULL,checked_at timestamptz DEFAULT now(),
 PRIMARY KEY(batch,book,lang,voice,page,par,policy),
 FOREIGN KEY(batch,book,lang,voice,page,par) REFERENCES audio_selection ON DELETE CASCADE
);
CREATE OR REPLACE VIEW audio_quality_summary AS
 SELECT q.batch,q.policy,q.recipe,q.book,q.lang,q.voice,q.page,
 split_part(key,'.',1) AS mode,split_part(key,'.',2) AS category,
 split_part(key,'.',3) AS reason,sum(value::int) AS requests
 FROM audio_quality q JOIN audio_current_selection USING(batch,book,lang,voice,page,par)
 CROSS JOIN LATERAL jsonb_each_text(q.counts)
 GROUP BY q.batch,q.policy,q.recipe,q.book,q.lang,q.voice,q.page,key;
