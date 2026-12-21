"use client";

import { supportsLanguage } from "@/types/languageOrder";
import { studySelection } from "../lib/readerUnit";
import { toast } from "sonner";
import { useMessages } from "@/app/hooks/useMessages";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { readerFonts } from "@/lib/reader-font";
import { createElement, useCallback, useLayoutEffect, useRef, useState } from "react";

import type { ReaderSession } from "../types/readerSession";
import type {
  DefineEntry,
  ExplainEntry,
} from "@/app/(protected)/documents/feature/components/Annotate/AnnotateCard";


import { annotate } from "../api/annotate";
import { saveGlossaryItem, loadGlossaryItems, deleteGlossaryItem } from "../api/glossaryItems";
import { makeAnnotateArgs, toAnnotateEntries } from "../types/annotate";
import {
  buildGlossaryItemSaveRequest,
  makeAnnotationKey,
  wordContext,
} from "../lib/practiceItemBuilders";

export type AnnotatePopoverController = {
  // Popover
  popoverOpen: boolean;
  anchorEl: HTMLElement | null;
  onPopoverOpenChange: (open: boolean) => void;

  // Word-selection / highlight locking
  lockedTargetIndex: number | null;
  lockedSourceIndices: number[];

  // annotation data
  explanationLoading: boolean;
  explanationError: boolean;
  onExplain: () => void;
  explainData: ExplainEntry | null;
  defineData: DefineEntry | null;

  // bookmarking
  isBookmarked: boolean | null;
  retryBookmark?: () => void;
  onBookmarkTarget?: (index: number | null) => void;
  onToggleBookmark: () => void;

  // interaction
  onTargetWordClick: (tgtIdx: number, el: HTMLElement) => void;
};

type UseAnnotatePopoverArgs = {
  session: ReaderSession | null;
  documentId: number | null;
  pageId: number | null;
  isSwapped: boolean;

  // annotate() API data
  srcLang: string;
  tgtLang: string;
};

// -------------------------
// Annotation Session Cache
// -------------------------
type CachedAnnotation = {
  defineData: DefineEntry;
  explainData: ExplainEntry;
}


export function useAnnotatePopover({
  session,
  documentId,
  pageId,
  isSwapped,
  srcLang,
  tgtLang,
}: UseAnnotatePopoverArgs): AnnotatePopoverController {
  const { savedToGlossary: savedMessage, saveError } = useMessages().reader.annotationCard;
  const { readerFont } = useUserPreferences();
  const logicalSrcLang = isSwapped ? tgtLang : srcLang;
  const logicalTgtLang = isSwapped ? srcLang : tgtLang;

  const pageWordKey = useCallback((wordId: number | number[], original = false) => {
    const block = isSwapped ? session?.alignment.src : session?.alignment.tgt;
    const ids = Array.isArray(wordId) ? wordId : [wordId];
    const source = ids.map(i => block?.sourceWordIds?.[i] ?? i);
    return makeAnnotationKey({
      documentId, pageId, tgtLang: logicalTgtLang,
      wordId: source.length === 1 ? source[0] : source,
      ...(session ? wordContext(session, isSwapped, ids[0], original) : { srcSentence: "", tgtSentence: "" }),
    });
  }, [documentId, pageId, logicalTgtLang, session, isSwapped]);

  // -------------------------
  // Annotation Popover State
  // -------------------------
  const [popoverOpen, setPopoverOpen] = useState(false);
  const [anchorEl, setAnchorEl] = useState<HTMLElement | null>(null);

  // -------------------------
  // Word-selection Locking
  // -------------------------
  const [lockedTargetIndex, setLockedTargetIndex] = useState<number | null>(null);
  const [lockedSourceIndices, setLockedSourceIndices] = useState<number[]>([]);

  // -------------------------
  // Annotation Data
  // -------------------------
  const [explanationLoading, setExplanationLoading] = useState(false);
  const [explainData, setExplainData] = useState<ExplainEntry | null>(null);
  const [defineData, setDefineData] = useState<DefineEntry | null>(null);
  const [explanationError, setExplanationError] = useState(false);
  const annotationCacheRef = useRef(new Map<string, Promise<CachedAnnotation> | CachedAnnotation>());

  // -------------------------
  // Glossary Items
  // -------------------------
  const [isBookmarked, setIsBookmarked] = useState<boolean | null>(null);
  // Keep successive saves/removals ordered per word while other notes remain usable.
  const pendingBookmarks = useRef(new Map<string, { desired: boolean; task: Promise<void> }>());
  const bookmark = useRef<{ key: string; target: number | null } | null>(null);
  const savedGlossaryIndexRef = useRef<Map<string, number>>(new Map());   // Maps annotation cache key -> DB glossary_item_id

  // Persisted glossary bookmark keys
  const savedGlossaryKeysLoadedRef = useRef(false);
  const savedGlossaryKeysLoadingRef = useRef<Promise<void> | null>(null);

  // Stale request guard
  const annotateReqIdRef = useRef(0);


  const logicalTargetToSource = isSwapped
    ? session?.alignment.align.srcToTgt
    : session?.alignment.align.tgtToSrc;

  /**************************
   * `ensureSavedGlossaryKeysLoaded()`
   * -- Load persisted glossary items once and index them by annotation key
   **************************/
  const ensureSavedGlossaryKeysLoaded = useCallback(async () => {
    if (savedGlossaryKeysLoadedRef.current) return;
    if (savedGlossaryKeysLoadingRef.current) {
      await savedGlossaryKeysLoadingRef.current;
      return;
    }

    savedGlossaryKeysLoadingRef.current = (async () => {
      const data = await loadGlossaryItems();
      
      const nextIndex = new Map<string, number>();
      
      for (const item of data.glossaryItems) {
        // Legacy group bookmarks sometimes stored the first word as the
        // anchor even though the review blank identifies a different word.
        const slice = item.definition.contextAlignment.sentence.tgt;
        const ids = slice.highlightedLocalWordIds.map(i => slice.globalWordIds[i]);
        const key = makeAnnotationKey({
          documentId: item.definition.documentId,
          pageId: item.definition.pageId,
          tgtLang: item.tgtLang,
          wordId: ids.length > 1 ? ids : ids[0] ?? item.definition.wordId,
          srcSentence: item.definition.srcSentence,
          tgtSentence: item.definition.tgtSentence,
        });
        
        nextIndex.set(key, item.glossaryItemId);
      }
      
      savedGlossaryIndexRef.current = nextIndex;
      savedGlossaryKeysLoadedRef.current = true;
    })().finally(() => {
      savedGlossaryKeysLoadingRef.current = null;
    });

    await savedGlossaryKeysLoadingRef.current;
  }, []);


  const reset = useCallback(() => {
    setLockedTargetIndex(null);
    setLockedSourceIndices([]);
    setAnchorEl(null);
    // Annotation Data
    setExplainData(null);
    setDefineData(null);
    // Bookmarked Glossary Item State
    setIsBookmarked(false);
    bookmark.current = null;

    setExplanationError(false);
    annotateReqIdRef.current++;
    setExplanationLoading(false);
  }, []);

  /**************************
   * `onPopoverOpenChange()`
   * -- Clear the locked selection / annotation state when the card closes
   **************************/
  const onPopoverOpenChange = useCallback(
    (open: boolean) => {
      setPopoverOpen(open);
      if (!open) reset();
    },
    [reset]
  );

  // A selection and its pending lookup belong to one page and reading direction.
  useLayoutEffect(() => {
    return () => onPopoverOpenChange(false);
  }, [documentId, pageId, logicalTgtLang, logicalSrcLang, session?.tgtText, onPopoverOpenChange]);

  // Save and Explain share the selected token(s), including their sentence
  // partners. Filling this cache never changes the visible card.
  const requestContext = useCallback((index: number, key: string, target: number | null) => {
    if (!session) throw new Error("Missing reader session");
    const args = makeAnnotateArgs({ session, srcLang, tgtLang, tgtIdx: target ?? index, isSwapped });
    const contentKey = JSON.stringify([logicalSrcLang, key, args.selectionIds, args.partnerIds]);
    const cache = annotationCacheRef.current;
    const cached = cache.get(contentKey);
    if (cached) return cached;

    const task = annotate({
      ...args,
      dictionaryFirst: [srcLang, tgtLang].some(lang => supportsLanguage("morphology", lang)) || ![srcLang, tgtLang].includes("ar"),
      wholeExpression: target === null,
      selectionIds: target === null ? args.selectionIds : [target],
    }).then(toAnnotateEntries).then(result => {
      cache.set(contentKey, result);
      return result;
    }, error => {
      cache.delete(contentKey);
      throw error;
    });
    cache.set(contentKey, task);
    return task;
  }, [session, isSwapped, srcLang, tgtLang, logicalSrcLang]);

  const onExplain = useCallback(async () => {
    if (!bookmark.current || lockedTargetIndex === null) return;
    const { key, target } = bookmark.current;
    const request = ++annotateReqIdRef.current;
    setExplanationError(false);
    try {
      const context = requestContext(lockedTargetIndex, key, target);
      // A completed background save can be displayed without a loading frame.
      if (context instanceof Promise) setExplanationLoading(true);
      const result = context instanceof Promise ? await context : context;
      if (request === annotateReqIdRef.current) {
        setDefineData(result.defineData);
        setExplainData(result.explainData);
      }
    } catch {
      if (request === annotateReqIdRef.current) setExplanationError(true);
    } finally {
      if (request === annotateReqIdRef.current) setExplanationLoading(false);
    }
  }, [lockedTargetIndex, requestContext]);

  const [failedBookmark, setFailedBookmark] = useState<string | null>(null);
  const onBookmarkTarget = useCallback((target: number | null) => {
    if (!session || lockedTargetIndex === null) return;
    const ids = studySelection(session.alignment, isSwapped, lockedTargetIndex).ids;
    const key = pageWordKey(target ?? ids);
    const originalKey = pageWordKey(target ?? ids, true);
    if (bookmark.current && bookmark.current.key !== key) {
      ++annotateReqIdRef.current;
      setDefineData(null);
      setExplainData(null);
      setExplanationError(false);
      setExplanationLoading(false);
    }
    bookmark.current = { key, target };
    setFailedBookmark(null);
    const update = () => {
      if (bookmark.current?.key === key) {
        // Reuse historical bookmarks for the same occurrence without rewriting saved snapshots.
        const saved = savedGlossaryIndexRef.current;
        const historical = saved.get(originalKey);
        if (historical !== undefined && !saved.has(key)) {
          saved.delete(originalKey);
          saved.set(key, historical);
        }
        setIsBookmarked(pendingBookmarks.current.get(key)?.desired ?? saved.has(key));
      }
    };
    if (documentId === null) setIsBookmarked(null);
    else if (savedGlossaryKeysLoadedRef.current) update();
    else {
      setIsBookmarked(null);
      void ensureSavedGlossaryKeysLoaded().then(update).catch(() => {
        if (bookmark.current?.key === key) setFailedBookmark(key);
      });
    }
  }, [documentId, ensureSavedGlossaryKeysLoaded, isSwapped, lockedTargetIndex, pageWordKey, session]);

  const onToggleBookmark = useCallback(() => {
    if (explanationLoading) return;
    if (!session || !bookmark.current || lockedTargetIndex === null || !savedGlossaryKeysLoadedRef.current) return;
    const { key, target } = bookmark.current;
    const pending = pendingBookmarks.current;
    const desired = !(pending.get(key)?.desired ?? savedGlossaryIndexRef.current.has(key));
    setIsBookmarked(desired);

    const task = (pending.get(key)?.task ?? Promise.resolve()).then(async () => {
      const index = savedGlossaryIndexRef.current;
      const id = index.get(key);
      if (desired && id == null) {
        const context = await requestContext(lockedTargetIndex, key, target);
        const payload = buildGlossaryItemSaveRequest({
          session, ...context, documentId, pageId, lockedTargetIndex: target ?? lockedTargetIndex, bookmarkTarget: target,
          logicalSrcLang, logicalTgtLang, isSwapped,
        });
        if (!payload) throw new Error("Missing vocabulary context");
        const saved = await saveGlossaryItem(payload);
        index.set(key, saved.glossaryItemId);
        const [beforeWord, afterWord] = savedMessage.split("{word}");
        const word = createElement(
          "strong",
          { lang: logicalTgtLang, className: `${readerFonts[readerFont].className} text-lg font-bold [overflow-wrap:anywhere]` },
          payload.definition.lemma || payload.definition.form,
        );
        const message = createElement("span", { className: "font-sans text-sm font-normal leading-snug" }, beforeWord, word, afterWord);
        toast.success(message, { id: key });
      } else if (!desired && id != null) {
        await deleteGlossaryItem(id);
        index.delete(key);
        toast.dismiss(key);
      }
    }).catch(() => { toast.error(saveError, { id: key }); }).finally(() => {
      if (pending.get(key)?.task !== task) return;
      pending.delete(key);
      if (bookmark.current?.key === key) {
        setIsBookmarked(savedGlossaryIndexRef.current.has(key));
      }
    });
    pending.set(key, { desired, task });
  }, [explanationLoading, lockedTargetIndex, requestContext, session, documentId, pageId, logicalSrcLang, logicalTgtLang, isSwapped, readerFont, savedMessage, saveError]);

  /**************************
   * `onTargetWordClick()`
   * -- Lock the selection without requesting a new annotation
   **************************/
  const onTargetWordClick = useCallback(
    async (tgtIdx: number, el: HTMLElement) => {
      if (!session) return;
      if (popoverOpen && tgtIdx === lockedTargetIndex) return;

      setDefineData(null);
      setExplainData(null);

      const srcIdxs = logicalTargetToSource?.[tgtIdx] ?? [];

      setLockedTargetIndex(tgtIdx);
      setLockedSourceIndices(srcIdxs);

      setAnchorEl(el);
      setPopoverOpen(true);

      ++annotateReqIdRef.current;
      setExplanationLoading(false);
      setExplanationError(false);

      bookmark.current = null;
      setIsBookmarked(null);
    },
    [session, popoverOpen, lockedTargetIndex, logicalTargetToSource]
  );

  return {
    popoverOpen,
    anchorEl,
    onPopoverOpenChange,

    lockedTargetIndex,
    lockedSourceIndices,

    explanationLoading,
    explanationError,
    onExplain,
    explainData,
    defineData,

    isBookmarked,
    retryBookmark: failedBookmark ? () => onBookmarkTarget(bookmark.current?.target ?? null) : undefined,
    onBookmarkTarget,
    onToggleBookmark,

    onTargetWordClick,
  };
}
