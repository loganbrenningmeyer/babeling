"use client";

import { studySelection } from "./readerUnit";
import type { ReaderSession } from "../types/readerSession";
import type { TokenBlock } from "../types/pageTranslation";
import type {
  GlossaryContextAlignment,
  GlossaryContextTokenSlice,
  GlossaryItemSaveRequest,
} from "../types/glossaryItem";
import type { AnnotateResponse } from "../types/annotate";
import type {
  DefineEntry,
  ExplainEntry,
} from "@/app/(protected)/documents/feature/components/Annotate/AnnotateCard";
import type { PracticeItem } from "@/app/(protected)/practice/feature/types/practiceItem";


/**************************
 * `makeAnnotationKey()`
 * -- Creates annotation cache key for the session, allowing recovering annotations
 *    without having to save them
 **************************/
export function makeAnnotationKey(args: {
  documentId: number | null;
  pageId: number | null;
  tgtLang: string;
  wordId: number | number[];
  srcSentence: string;
  tgtSentence: string;
}) {
  return JSON.stringify([args.documentId, args.pageId, args.tgtLang, args.wordId,
    args.srcSentence, args.tgtSentence]);
}


export function wordContext(session: ReaderSession, isSwapped: boolean, wordId: number, original = false) {
  const src = isSwapped ? session.alignment.tgt : session.alignment.src;
  const tgt = isSwapped ? session.alignment.src : session.alignment.tgt;
  const sentId = tgt.sentIds[wordId];
  const sentence = (block: TokenBlock) => (block.sentToWordIds[sentId] ?? [])
    .map(index => (original ? block.originalWords?.[index] ?? block.words[index] : block.words[index]) + block.spaces[index]).join("");
  return { srcSentence: sentence(src), tgtSentence: sentence(tgt) };
}

/**************************
 * `buildContextTokenSlice()`
 * -- Copy a sentence or paragraph for the glossary / remap highlights to slice-local indices
 **************************/
export function buildContextTokenSlice(args: {
  block: TokenBlock;
  sliceGlobalWordIds: number[];
  highlightedGlobalWordIds: Set<number>;
  partnerGlobalWordIds?: Set<number>;
}): GlossaryContextTokenSlice {
  const { block, sliceGlobalWordIds, highlightedGlobalWordIds, partnerGlobalWordIds } = args;

  // Filter out-of-bounds word IDs
  const ids = sliceGlobalWordIds.filter(
    (i) => i >= 0 && i < block.words.length && i < block.spaces.length
  );

  const localIds = (selected: Set<number>) => ids.flatMap((id, i) => selected.has(id) ? [i] : []);

  return {
    words: ids.map((i) => block.words[i]),
    spaces: ids.map((i) => block.spaces[i]),
    globalWordIds: ids.map(i => block.sourceWordIds?.[i] ?? i),
    partnerLocalWordIds: partnerGlobalWordIds ? localIds(partnerGlobalWordIds) : undefined,
    highlightedLocalWordIds: localIds(highlightedGlobalWordIds),
  };
}


/**************************
 * `buildGlossaryContextAlignment()`
 * -- Capture sentence / paragraph context in the reader's current study direction
 **************************/
export function buildGlossaryContextAlignment(args: {
  session: ReaderSession;
  tgtIdx: number;
  isSwapped: boolean;
  learningIndex?: number | null;
}): GlossaryContextAlignment {
  const { session, tgtIdx, isSwapped } = args;
  // The clicked word indexes the displayed target, so swap the link map with the panes.
  const src = isSwapped ? session.alignment.tgt : session.alignment.src;
  const tgt = isSwapped ? session.alignment.src : session.alignment.tgt;
  const targetToSource = isSwapped
    ? session.alignment.align.srcToTgt
    : session.alignment.align.tgtToSrc;

  const sentId = tgt.sentIds[tgtIdx];
  const parId = tgt.parIds[tgtIdx];

  const srcAlignedGlobal = new Set(targetToSource[tgtIdx] ?? []);
  const group = studySelection(session.alignment, isSwapped, tgtIdx).ids;
  const focus = args.learningIndex;
  const selected = new Set(focus != null && group.includes(focus) ? [focus] : group);
  const partners = new Set(group.filter(id => !selected.has(id)));

  return {
    sentence: {
      src: buildContextTokenSlice({
        block: src,
        sliceGlobalWordIds: src.sentToWordIds[sentId],
        highlightedGlobalWordIds: srcAlignedGlobal,
      }),
      tgt: buildContextTokenSlice({
        block: tgt,
        sliceGlobalWordIds: tgt.sentToWordIds[sentId],
        highlightedGlobalWordIds: selected,
        partnerGlobalWordIds: partners,
      }),
    },
    paragraph: {
      src: buildContextTokenSlice({
        block: src,
        sliceGlobalWordIds: src.parToWordIds[parId],
        highlightedGlobalWordIds: srcAlignedGlobal,
      }),
      tgt: buildContextTokenSlice({
        block: tgt,
        sliceGlobalWordIds: tgt.parToWordIds[parId],
        highlightedGlobalWordIds: selected,
        partnerGlobalWordIds: partners,
      }),
    },
  };
}


/**************************
 * `buildGlossaryItemSaveRequest()`
 * -- Helper to construct glossary item save request data
 **************************/
export function buildGlossaryItemSaveRequest(args: {
  session: ReaderSession | null;
  defineData: DefineEntry | null;
  explainData: ExplainEntry | null;
  documentId: number | null;
  pageId: number | null;
  lockedTargetIndex: number | null;
  bookmarkTarget?: number | null;
  logicalSrcLang: string;
  logicalTgtLang: string;
  isSwapped: boolean;
}): GlossaryItemSaveRequest | null {
  const {
    session,
    defineData,
    explainData,
    documentId,
    pageId,
    lockedTargetIndex,
    logicalSrcLang,
    logicalTgtLang,
    isSwapped,
  } = args;

  if (!session) return null;
  if (!defineData || !explainData) return null;
  if (documentId == null || pageId == null) return null;
  if (lockedTargetIndex == null) return null;

  const logicalTargetBlock = isSwapped
    ? session.alignment.src
    : session.alignment.tgt;
  const sentId = logicalTargetBlock.sentIds[lockedTargetIndex];
  const parId = logicalTargetBlock.parIds[lockedTargetIndex];
  if (sentId == null || parId == null) return null;

  // Explicit reader targets take precedence over inferred targets from older cards.
  const group = studySelection(session.alignment, isSwapped, lockedTargetIndex).ids;
  const explicit = args.bookmarkTarget !== undefined;
  const target = explicit ? args.bookmarkTarget : defineData.learningIndex;
  if (explicit && target != null && !group.includes(target)) return null;
  const focus = target != null && group.includes(target) ? target : null;
  const anchor = explicit ? focus ?? group[0] : group[0];
  const contextAlignment = buildGlossaryContextAlignment({
    learningIndex: focus,
    session,
    tgtIdx: lockedTargetIndex,
    isSwapped,
  });

  return {
    srcLang: logicalSrcLang,
    tgtLang: logicalTgtLang,
    definition: {
      form: focus == null || explicit ? defineData.form : logicalTargetBlock.words[focus],
      senseKey: defineData.senseKey,
      posForm: defineData.posForm || null,
      ipaForm: (explicit || focus == null ? defineData.ipaForm : defineData.learningIpa) || null,
      lemma: defineData.lemma || null,
      posLemma: defineData.posLemma || null,
      ipaLemma: defineData.ipaLemma || null,
      gloss: defineData.gloss,
      srcSentence: defineData.srcSentence,
      srcParagraph: defineData.srcParagraph,
      tgtSentence: defineData.tgtSentence,
      tgtParagraph: defineData.tgtParagraph,
      contextAlignment,
      documentId,
      pageId,
      parId,
      sentId,
      wordId: logicalTargetBlock.sourceWordIds?.[anchor] ?? anchor,
    },
    usage: {
      explanation: explainData.explanation,
      examples: explainData.examples,
    },
  };
}


/**************************
 * `buildPracticeItemFromAnnotateResponse()`
 * -- Convert a page annotation response into a shared `PracticeItem`
 **************************/
export function buildPracticeItemFromAnnotateResponse(args: {
  annotateResponse: AnnotateResponse;
  session: ReaderSession;
  documentId: number;
  pageId: number;
  documentTitle: string;
  logicalSrcLang: string;
  logicalTgtLang: string;
  tgtIdx: number;
  isSwapped: boolean;
}): PracticeItem {
  const {
    annotateResponse,
    session,
    documentId,
    pageId,
    documentTitle,
    logicalSrcLang,
    logicalTgtLang,
    tgtIdx,
    isSwapped,
  } = args;

  const logicalTargetBlock = isSwapped
    ? session.alignment.src
    : session.alignment.tgt;
  const sentId = logicalTargetBlock.sentIds[tgtIdx];
  const originalId = logicalTargetBlock.sourceWordIds?.[tgtIdx] ?? tgtIdx;
  const parId = logicalTargetBlock.parIds[tgtIdx];

  return {
    practiceItemId: makeAnnotationKey({
      documentId,
      pageId,
      tgtLang: logicalTgtLang,
      wordId: originalId,
      srcSentence: annotateResponse.definition.srcSentence,
      tgtSentence: annotateResponse.definition.tgtSentence,
    }),
    source: "page",
    savedGlossaryItemId: null,
    documentTitle,
    srcLang: logicalSrcLang,
    tgtLang: logicalTgtLang,
    definition: {
      form: annotateResponse.definition.form,
      senseKey: annotateResponse.definition.senseKey,
      posForm: annotateResponse.definition.posForm || null,
      ipaForm: annotateResponse.definition.ipaForm || null,
      lemma: annotateResponse.definition.lemma || null,
      posLemma: annotateResponse.definition.posLemma || null,
      ipaLemma: annotateResponse.definition.ipaLemma || null,
      gloss: annotateResponse.definition.gloss,
      srcSentence: annotateResponse.definition.srcSentence,
      srcParagraph: annotateResponse.definition.srcParagraph,
      tgtSentence: annotateResponse.definition.tgtSentence,
      tgtParagraph: annotateResponse.definition.tgtParagraph,
      contextAlignment: buildGlossaryContextAlignment({
        session,
        tgtIdx,
        isSwapped,
      }),
      documentId,
      pageId,
      sentId,
      parId,
      wordId: originalId,
    },
    usage: {
      explanation: annotateResponse.usage.explanation,
      examples: annotateResponse.usage.examples,
    },
  };
}
