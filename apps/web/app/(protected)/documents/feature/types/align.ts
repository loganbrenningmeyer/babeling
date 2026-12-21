import type { AlignmentPayload } from "./pageTranslation"
import type { TranslateSentence, TranslateSentenceDTO, TranslateParagraph, TranslateParagraphDTO } from "./translate";

// -------------------------
// Frontend
// -------------------------
export type AlignRequest = {
  paragraphs: TranslateParagraph[];
  srcLang: string;
  tgtLang: string;
};

// -------------------------
// Backend return type
// -------------------------
export type AlignResponseDTO = AlignmentPayload;

// Rename the fields for the API while preserving the translator's sentence ID.
export function toSentenceDTO(sent: TranslateSentence): TranslateSentenceDTO {
  return {
    sent_id: sent.sentId,
    source_gap: sent.sourceGap,
    source: sent.source,
    target: sent.target,
  };
}

export function toParagraphDTO(par: TranslateParagraph): TranslateParagraphDTO {
  return {
    par_id: par.parId,
    sentences: par.sentences.map(toSentenceDTO),
  };
}

export function toParagraphsDTO(
  paragraphs: TranslateParagraph[]
): TranslateParagraphDTO[] {
  return paragraphs.map(toParagraphDTO);
}
