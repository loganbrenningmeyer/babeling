import {
  GlossaryItemDefinition,
  GlossaryItemUsage,
  GlossaryItemDefinitionDTO,
  GlossaryItemUsageDTO,
  fromGlossaryContextAlignmentDTO,
} from "@/app/(protected)/documents/feature/types/glossaryItem";

export type LibraryGlossaryItem = {
  blankChoices?: string[] | null;
  reviewChoices?: string[] | null;
  reviewPending?: boolean;
  meaningId?: string;
  glossaryItemId: number;
  documentTitle: string;
  documentAuthor?: string | null;
  documentOriginalLang?: string;
  srcLang: string;
  tgtLang: string;
  // Share definition / usage with the reader so the library retains the original context.
  definition: GlossaryItemDefinition;
  usage: GlossaryItemUsage;
  createdAt: string;
};

export type LibraryGlossaryItemsResponse = {
  glossaryItems: LibraryGlossaryItem[];
};

export type LibraryGlossaryItemDTO = {
  blank_choices?: string[] | null;
  review_choices?: string[] | null;
  review_pending?: boolean;
  meaning_id?: string;
  glossary_item_id: number;
  document_title: string;
  document_author?: string | null;
  document_original_lang?: string;
  src_lang: string;
  tgt_lang: string;
  definition: GlossaryItemDefinitionDTO;
  usage: GlossaryItemUsageDTO;
  created_at: string;
};

export type LibraryGlossaryItemsResponseDTO = {
  glossary_items: LibraryGlossaryItemDTO[];
};

export function fromLibraryGlossaryItemDTO(
  dto: LibraryGlossaryItemDTO
): LibraryGlossaryItem {
  if (!Number.isSafeInteger(dto.glossary_item_id) || typeof dto.definition.form !== "string" ||
      typeof dto.definition.gloss !== "string" || !Array.isArray(dto.usage.examples)) {
    throw new Error("Invalid vocabulary item");
  }
  return {
    blankChoices: dto.blank_choices,
    reviewChoices: dto.review_choices,
    reviewPending: dto.review_pending,
    meaningId: dto.meaning_id,
    glossaryItemId: dto.glossary_item_id,
    documentTitle: dto.document_title,
    documentAuthor: dto.document_author,
    documentOriginalLang: dto.document_original_lang,
    srcLang: dto.src_lang,
    tgtLang: dto.tgt_lang,
    definition: {
      form: dto.definition.form,
      posForm: dto.definition.pos_form,
      ipaForm: dto.definition.ipa_form,
      lemma: dto.definition.lemma,
      posLemma: dto.definition.pos_lemma,
      ipaLemma: dto.definition.ipa_lemma,
      senseKey: dto.definition.sense_key,
      gloss: dto.definition.gloss,
      srcSentence: dto.definition.src_sentence,
      srcParagraph: dto.definition.src_paragraph,
      tgtSentence: dto.definition.tgt_sentence,
      tgtParagraph: dto.definition.tgt_paragraph,
      contextAlignment: fromGlossaryContextAlignmentDTO(dto.definition.context_alignment),
      documentId: dto.definition.document_id,
      pageId: dto.definition.page_id,
      parId: dto.definition.par_id,
      sentId: dto.definition.sent_id,
      wordId: dto.definition.word_id,
    },
    usage: {
      explanation: dto.usage.explanation,
      examples: dto.usage.examples,
    },
    createdAt: dto.created_at,
  };
}

export function fromLibraryGlossaryItemsResponseDTO(
  dto: LibraryGlossaryItemsResponseDTO
): LibraryGlossaryItemsResponse {
  return {
    glossaryItems: dto.glossary_items.map(fromLibraryGlossaryItemDTO),
  };
}
