import { readerUnit, studySelection } from "../lib/readerUnit";
import type { ReaderSession } from "./readerSession";
import type { DefineEntry, ExplainEntry } from "../components/Annotate/AnnotateCard";

// -------------------------
// Frontend return types
// -------------------------
// Keep page-wide word offsets and group IDs so the API can rebuild the selected context.
export type AnnotateDomainData = {
  words: string[];
  spaces: string[];
  sentIds: number[];
  parIds: number[];
};

export type AnnotateDefinitionData = {
  senseKey?: string | null;
  form: string;
  posForm: string;
  ipaForm: string;
  learningIndex?: number | null;
  learningIpa?: string | null;

  lemma: string;
  posLemma: string;
  ipaLemma: string;

  gloss: string;

  srcSentence: string;
  srcParagraph: string;
  tgtSentence: string;
  tgtParagraph: string;
};

export type AnnotateExample = {
  source: string;
  target: string;
};

export type AnnotateUsageData = {
  explanation: string;
  examples: AnnotateExample[];
};

export type AnnotateResponse = {
  definition: AnnotateDefinitionData;
  usage: AnnotateUsageData;
}

// -------------------------
// Backend return types
// -------------------------
export type AnnotateDomainDataDTO = {
  words: string[];
  spaces: string[];
  sent_ids: number[];
  par_ids: number[];
};

export type AnnotateDefinitionDataDTO = {
  sense_key?: string | null;
  form: string;
  pos_form: string;
  ipa_form: string;
  learning_index?: number | null;
  learning_ipa?: string | null;

  lemma: string;
  pos_lemma: string;
  ipa_lemma: string;

  gloss: string;

  src_sentence: string;
  src_paragraph: string;
  tgt_sentence: string;
  tgt_paragraph: string;
};

export type AnnotateUsageDataDTO = {
  explanation: string;
  examples: AnnotateExample[];
};

export type AnnotateResponseDTO = {
  definition: AnnotateDefinitionDataDTO;
  usage: AnnotateUsageDataDTO;
};

export type AnnotateRequestDTO = {
  dictionary_first?: boolean;
  whole_expression?: boolean;
  src_lang: string;
  tgt_lang: string;

  src: AnnotateDomainDataDTO;
  tgt: AnnotateDomainDataDTO;

  tgt_to_src: Record<number, number[]> | Record<string, number[]>;
  tgt_idx: number;
  selection_ids?: number[];
  partner_ids?: number[];
}

// =========================
// ( Annotate Function Helpers )
// -- AnnotateArgs: Defines annotate() API call args
// -- makeAnnotateArgs(): Converts inputs to AnnotateArgs
// -- toAnnotateEntries(): Converts annotate() API call response to DefineEntry / ExplainEntry
// =========================
export type AnnotateArgs = {
  dictionaryFirst?: boolean;
  wholeExpression?: boolean;
  srcLang: string;
  tgtLang: string;

  src: AnnotateDomainData;
  tgt: AnnotateDomainData;

  tgtToSrc: Record<number, number[]>;
  selectionIds?: number[];
  partnerIds?: number[];
  tgtIdx: number;
};

export function makeAnnotateArgs(args: {
  session: ReaderSession;
  srcLang: string;
  tgtLang: string;
  tgtIdx: number;
  isSwapped: boolean;
}): AnnotateArgs {
  const { session, srcLang, tgtLang, tgtIdx, isSwapped } = args;

  const srcBlock = isSwapped ? session.alignment.tgt : session.alignment.src;
  const tgtBlock = isSwapped ? session.alignment.src : session.alignment.tgt;
  const targetToSourceMap = isSwapped
    ? session.alignment.align.srcToTgt
    : session.alignment.align.tgtToSrc;

  return {
    srcLang: isSwapped ? tgtLang : srcLang,
    tgtLang: isSwapped ? srcLang : tgtLang,
    src: {
      words: srcBlock.words,
      spaces: srcBlock.spaces,
      sentIds: srcBlock.sentIds,
      parIds: srcBlock.parIds,
    },
    tgt: {
      words: tgtBlock.words,
      spaces: tgtBlock.spaces,
      sentIds: tgtBlock.sentIds,
      parIds: tgtBlock.parIds,
    },
    tgtToSrc: targetToSourceMap,
    selectionIds: studySelection(session.alignment, isSwapped, tgtIdx).ids,
    partnerIds: readerUnit(session.alignment, false, isSwapped, tgtIdx).slice(1),
    tgtIdx,
  };
}

export function toAnnotateEntries(res: AnnotateResponse): {
  explainData: ExplainEntry;
  defineData: DefineEntry;
} {
  return {
    explainData: {
      explanation: res.usage.explanation,
      examples: res.usage.examples,
    },
    defineData: {
      form: res.definition.form,
      senseKey: res.definition.senseKey,
      posForm: res.definition.posForm,
      ipaForm: res.definition.ipaForm,
      learningIndex: res.definition.learningIndex,
      learningIpa: res.definition.learningIpa,

      lemma: res.definition.lemma,
      posLemma: res.definition.posLemma,
      ipaLemma: res.definition.ipaLemma,

      gloss: res.definition.gloss,

      srcSentence: res.definition.srcSentence,
      srcParagraph: res.definition.srcParagraph,
      tgtSentence: res.definition.tgtSentence,
      tgtParagraph: res.definition.tgtParagraph,
    },
  };
}
