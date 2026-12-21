export type Bookmark = {
  tgtLang: string;
  currentPageNumber: number;
  folio?: number;
  lastReadAt: string;
  studyOriginal: boolean | null;
};

export type LibraryDocument = {
  id: number;
  title: string;
  author: string | null;
  catalogBookId?: string | null;
  catalogTitle?: string | null;
  catalogAuthor?: string | null;
  originalLang?: string | null;
  srcText: string;
  srcLang: string;
  sourceKind?: string;
  totalPages: number;
  coverImageSrc: string | null;
  lastOpenedAt: string | null;
  // Used as the initial resume language until translation progress loads.
  latestTgtLang: string | null;
  bookmarks?: Bookmark[];
};

export type LibraryDocumentResponse = {
  documents: LibraryDocument[];
};

export type LibraryDocumentDTO = {
  id: number;
  title: string;
  author: string | null;
  src_text: string;
  src_lang: string;
  source_kind?: string;
  total_pages: number;
  catalog_title?: string | null;
  catalog_author?: string | null;
  original_lang?: string | null;
  catalog_book_id?: string | null;
  cover_url: string | null;
  cover_image_id: number | null;
  last_opened_at: string | null;
  latest_tgt_lang: string | null;
  bookmarks?: { tgt_lang: string; page: number; folio?: number; last_read_at: string; study_original: boolean | null }[];
};

export type LibraryDocumentResponseDTO = {
  documents: LibraryDocumentDTO[];
};

export function fromLibraryDocumentDTO(
  dto: LibraryDocumentDTO
): LibraryDocument {
  if (!Number.isSafeInteger(dto.id) || typeof dto.title !== "string" || !dto.src_lang ||
      (dto.bookmarks && !dto.bookmarks.every(b => typeof b.tgt_lang === "string" && Number.isSafeInteger(b.page)))) {
    throw new Error("Invalid library document");
  }
  return {
    id: dto.id,
    title: dto.title,
    author: dto.author,
    catalogBookId: dto.catalog_book_id,
    catalogTitle: dto.catalog_title,
    catalogAuthor: dto.catalog_author,
    originalLang: dto.original_lang,
    srcText: dto.src_text,
    srcLang: dto.src_lang,
    sourceKind: dto.source_kind,
    totalPages: dto.total_pages,
    coverImageSrc: dto.cover_url,
    lastOpenedAt: dto.last_opened_at,
    latestTgtLang: dto.latest_tgt_lang,
    bookmarks: dto.bookmarks?.map(b => ({
      tgtLang: b.tgt_lang, currentPageNumber: b.page, folio: b.folio, lastReadAt: b.last_read_at, studyOriginal: b.study_original,
    })),
  };
}

export function fromLibraryDocumentResponseDTO(
  dto: LibraryDocumentResponseDTO
): LibraryDocumentResponse {
  return {
    documents: dto.documents.map(fromLibraryDocumentDTO),
  };
}
