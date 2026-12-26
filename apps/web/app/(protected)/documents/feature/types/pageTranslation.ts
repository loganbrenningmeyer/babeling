// -------------------------
// Frontend types
// -------------------------
export type TokenBlock = {
  japaneseClips?: import("@/lib/japaneseClip").JapaneseClips;
  // Original (pre-modernization) surface by display index for EPUB offsets.
  sourceWordIds?: number[];
  originalWords?: Record<number, string>;
  words: string[];
  spaces: string[];
  sentIds: number[];
  parIds: number[];
  // Group lookups resolve a sentence / paragraph to its page-wide word indices.
  sentToParIds: Record<number, number>;
  sentToWordIds: Record<number, number[]>;
  parToSentIds: Record<number, number[]>;
  parToWordIds: Record<number, number[]>;
};

export type AlignmentMap = {
  srcToTgt: Record<number, number[]>;
  tgtToSrc: Record<number, number[]>;
};

export type AlignmentPayload = {
  readerAlignmentVersion?: number;
  src: TokenBlock;
  tgt: TokenBlock;
  align: AlignmentMap;
};

export type PageTranslation = {
  id: number;
  documentPageId: number;
  srcLang: string;
  tgtLang: string;
  translatedText: string;
  alignmentData: AlignmentPayload;
}

// -------------------------
// Backend return types
// -------------------------
export type PageTranslationDTO = {
  id: number;
  document_page_id: number;
  src_lang: string;
  tgt_lang: string;
  translated_text: string;
  alignment_data: AlignmentPayload;
}

export type PageTranslationResponseDTO = {
  page_translation: PageTranslationDTO | null;
  refresh_personal?: boolean;
}
