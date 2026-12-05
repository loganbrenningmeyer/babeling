CREATE TABLE catalog_books (
    book_id TEXT NOT NULL,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    original_lang TEXT NOT NULL,
    genres TEXT[] NOT NULL,
    cover_path TEXT,
    source_url TEXT,
    build_signature TEXT NOT NULL,
    published_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (book_id)
);

CREATE TABLE catalog_editions (
    book_id TEXT NOT NULL,
    lang TEXT NOT NULL,
    document_id BIGINT NOT NULL,
    display_title TEXT NOT NULL,
    PRIMARY KEY (book_id, lang),
    FOREIGN KEY(book_id) REFERENCES catalog_books (book_id),
    FOREIGN KEY(document_id) REFERENCES documents (id)
);

CREATE TABLE catalog_language_pairs (
    book_id TEXT NOT NULL,
    reading_lang TEXT NOT NULL,
    reference_lang TEXT NOT NULL,
    PRIMARY KEY (book_id, reading_lang, reference_lang),
    FOREIGN KEY(book_id, reading_lang) REFERENCES catalog_editions (book_id, lang),
    FOREIGN KEY(book_id, reference_lang) REFERENCES catalog_editions (book_id, lang),
    CONSTRAINT ck_catalog_distinct_languages CHECK (reading_lang <> reference_lang)
);
