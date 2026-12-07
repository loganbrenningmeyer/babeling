ALTER TABLE document_page_blocks ADD COLUMN IF NOT EXISTS display json;
ALTER TABLE documents ADD COLUMN IF NOT EXISTS epub_display_version integer;
