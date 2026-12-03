-- Legacy EPUBs continue through the parser so missing illustrations can be recovered.
ALTER TABLE documents ADD COLUMN IF NOT EXISTS epub_images_complete boolean;
