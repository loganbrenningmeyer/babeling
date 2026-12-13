"use client";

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

  const pageWordKey = useCallback((wordId: number) => makeAnnotationKey({
    documentId, pageId, tgtLang: logicalTgtLang, wordId,
    ...(session ? wordContext(session, isSwapped, wordId) : { srcSentence: "", tgtSentence: "" }),
  }), [documentId, pageId, logicalTgtLang, session, isSwapped]);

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
  const annotationCacheRef = useRef(new Map<string, Promise<CachedAnnotation>>());

  // -------------------------
  // Glossary Items
  // -------------------------
  const [isBookmarked, setIsBookmarked] = useState<boolean | null>(null);
  // Keep successive saves/removals ordered per word while other notes remain usable.
  const pendingBookmarks = useRef(new Map<string, { desired: boolean; task: Promise<void> }>());
  const activeKey = useRef<string | null>(null);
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
        const key = makeAnnotationKey({
          documentId: item.definition.documentId,
          pageId: item.definition.pageId,
          tgtLang: item.tgtLang,
          wordId: item.definition.wordId,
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
    activeKey.current = null;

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

  // Share pending and completed explanations across clicks, Explain and Save.
  // A save retains its original selection even if the reader moves on.
  const requestContext = useCallback(async (index: number, key: string, cachedOnly = false) => {
    if (!session) return;
    const ids = studySelection(session.alignment, isSwapped, index).ids;
    const contentKey = JSON.stringify([logicalSrcLang, key, ids]);
    const cache = annotationCacheRef.current;
    let task = cache.get(contentKey);
    if (!task) {
      if (cachedOnly) return;
      task = annotate({
        ...makeAnnotateArgs({ session, srcLang, tgtLang, tgtIdx: index, isSwapped }),
        dictionaryFirst: true,
      }).then(toAnnotateEntries);
      cache.set(contentKey, task);
    }
    const request = annotateReqIdRef.current;
    const current = () => request === annotateReqIdRef.current && activeKey.current === key;
    if (current()) {
      setExplanationError(false);
      setExplanationLoading(true);
    }
    try {
      const result = await task;
      if (current()) {
        setDefineData(result.defineData);
        setExplainData(result.explainData);
      }
      return result;
    } catch {
      if (cache.get(contentKey) === task) cache.delete(contentKey);
      if (current()) setExplanationError(true);
    } finally {
      if (current()) setExplanationLoading(false);
    }
  }, [session, isSwapped, srcLang, tgtLang, logicalSrcLang]);

  const onExplain = useCallback(() => {
    if (lockedTargetIndex !== null && activeKey.current)
      void requestContext(lockedTargetIndex, activeKey.current);
  }, [lockedTargetIndex, requestContext]);

  const onToggleBookmark = useCallback(() => {
    if (explanationLoading) return;
    const key = activeKey.current;
    if (!key || lockedTargetIndex === null || !savedGlossaryKeysLoadedRef.current) return;
    const pending = pendingBookmarks.current;
    const desired = !(pending.get(key)?.desired ?? savedGlossaryIndexRef.current.has(key));
    setIsBookmarked(desired);

    const task = (pending.get(key)?.task ?? Promise.resolve()).then(async () => {
      const index = savedGlossaryIndexRef.current;
      const id = index.get(key);
      if (desired && id == null) {
        const context = await requestContext(lockedTargetIndex, key);
        if (!context) throw new Error("Incomplete annotation");
        const payload = buildGlossaryItemSaveRequest({
          session, ...context, documentId, pageId, lockedTargetIndex,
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
      if (activeKey.current === key) {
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
      setIsBookmarked(false);


      const srcIdxs = logicalTargetToSource?.[tgtIdx] ?? [];

      setLockedTargetIndex(tgtIdx);
      setLockedSourceIndices(srcIdxs);

      setAnchorEl(el);
      setPopoverOpen(true);

      const reqId = ++annotateReqIdRef.current;
      setExplanationLoading(false);
      setExplanationError(false);

      // -------------------------
      // Check annotation cache
      // -------------------------
      const selection = studySelection(session.alignment, isSwapped, tgtIdx);
      const key = pageWordKey(selection.ids[0]);
      activeKey.current = key;

      // -------------------------
      // Hydrate bookmarks from DB
      // -------------------------
      const updateBookmark = () => {
        if (annotateReqIdRef.current === reqId) {
          setIsBookmarked(pendingBookmarks.current.get(key)?.desired ?? savedGlossaryIndexRef.current.has(key));
        }
      };
      if (documentId === null) {
        setIsBookmarked(null);
      } else if (savedGlossaryKeysLoadedRef.current) {
        updateBookmark();
      } else {
        setIsBookmarked(null);
        void ensureSavedGlossaryKeysLoaded().then(updateBookmark).catch(console.error);
      }

      void requestContext(tgtIdx, key, true);
    },
    [session, popoverOpen, lockedTargetIndex, logicalTargetToSource, isSwapped,
      pageWordKey, documentId, ensureSavedGlossaryKeysLoaded, requestContext]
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
    onToggleBookmark,

    onTargetWordClick,
  };
}
