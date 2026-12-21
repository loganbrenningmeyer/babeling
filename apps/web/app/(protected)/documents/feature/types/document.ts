// -------------------------
// Frontend return types
// -------------------------
export type HiddenRows = [expectedRows: number, ordinals: number[]];
export type ReadingView = { notice?: string; skip: number[]; hide: Record<string, HiddenRows> };

export type SavedPage = {
  hiddenRows?: HiddenRows;
  pdfLayoutId?: number | null;
  id: number;
  pageNumber: number;
  srcText: string;
  sectionId: number | null;
  sectionPageIndex: number | null;
  blocks: SavedPageBlock[];
};

// Plain text can render from srcText. Imported pages also retain ordered text / image blocks.
export type EpubRun = {
  text: string;
  color?: string;
  italic?: boolean;
  bold?: boolean;
  breaks?: number;
  indent?: number | string;
  lineIndent?: string;
};
export type EpubDisplay = {
  verse?: boolean;
  paragraph?: {
    indent?: string;
    before?: "tight" | "spaced";
    after?: "tight" | "spaced";
  };
  align?: "left" | "right" | "center" | "justify";
  runs?: EpubRun[];
};

export type SavedPageBlock = {
  id: number;
  blockIndex: number;
  blockType: "text" | "image";
  display?: EpubDisplay | null;
  tag: string | null;
  text: string | null;
  documentImageId: number | null;
  alt: string | null;
};

export type LoadedSection = {
  id: number;
  title: string;
  depth: number;
  parentSectionId: number | null;
  orderIndex: number;
  firstPageNumber: number;
  lastPageNumber: number;
};

export type LoadedDocumentImage = {
  id: number;
  mediaType: string | null;
  byteLength: number;
};

export type LoadedDocument = {
  readingView?: ReadingView | null;
  studyDirections?: Record<string, boolean> | null;
  studyOriginal: boolean | null;
  documentId: number;
  title: string;
  author: string | null;
  sourceKind: string;
  catalogBookId: string | null;
  coverImageSrc: string | null;
  originalLang: string | null;
  srcLang: string;
  tgtLang: string | null;
  totalPages: number;
  pages: SavedPage[];
  sections: LoadedSection[];
  images: LoadedDocumentImage[];
};


// -------------------------
// Backend return types
// -------------------------
export type SavedPageDTO = {
  pdf_layout_id?: number | null;
  id: number;
  page_number: number;
  src_text: string;
  section_id: number | null;
  section_page_index: number | null;
  blocks: SavedPageBlockDTO[];
};

export type SavedPageBlockDTO = {
  id: number;
  block_index: number;
  block_type: "text" | "image";
  display?: EpubDisplay | null;
  tag: string | null;
  text: string | null;
  document_image_id: number | null;
  alt: string | null;
};

export type LoadedSectionDTO = {
  id: number;
  title: string;
  depth: number;
  parent_section_id: number | null;
  order_index: number;
  first_page_number: number;
  last_page_number: number;
};

export type LoadedDocumentImageDTO = {
  id: number;
  media_type: string | null;
  byte_length: number;
};

export type LoadedDocumentDTO = {
  reading_view?: ReadingView | null;
  study_directions?: Record<string, boolean> | null;
  study_original: boolean | null;
  document_id: number;
  title: string;
  author: string | null;
  source_kind: string;
  catalog_book_id?: string | null;
  original_lang?: string | null;
  cover_url: string | null;
  cover_image_id: number | null;
  src_lang: string;
  tgt_lang: string | null;
  total_pages?: number;
  pages: SavedPageDTO[];
  sections: LoadedSectionDTO[];
  images: LoadedDocumentImageDTO[];
};
