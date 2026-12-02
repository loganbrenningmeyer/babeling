-- NULL follows the reader's default study direction.
ALTER TABLE user_documents ADD COLUMN IF NOT EXISTS study_original boolean;
