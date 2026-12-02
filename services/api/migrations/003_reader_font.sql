-- Use the existing reader font for accounts created before the preference was added.
ALTER TABLE user_preferences ADD COLUMN IF NOT EXISTS reader_font text NOT NULL DEFAULT 'lora';
