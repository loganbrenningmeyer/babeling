-- Store the rename on the library entry so the shared document keeps its title.
ALTER TABLE user_documents ADD COLUMN IF NOT EXISTS custom_title text;
