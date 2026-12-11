"use client";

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
import type { GlossaryItemSaveRequest } from "../types/glossaryItem";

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
  explainData: ExplainEntry | null;
  defineData: DefineEntry | null;

  // bookmarking (local for now)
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
  const savedMessage = useMessages().reader.annotationCard.savedToGlossary;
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
  const annotationCacheRef = useRef<Map<string, CachedAnnotation>>(new Map());

  // -------------------------
  // Glossary Items
  // -------------------------
  const [isBookmarked, setIsBookmarked] = useState<boolean | null>(null);
  // Keep successive saves/removals ordered per word while other notes remain usable.
  const pendingBookmarks = useRef(new Map<string, { desired: boolean; task: Promise<void> }>());
  const activeKey = useRef<string | null>(null);
  const savedGlossaryIndexRef = useRef<Map<string, number>>(new Map());   // Maps annotation cache key -> DB glossary_item_id

  // Persisted glossary bookmark keys
  const savedGlossaryKeysRef = useRef<Set<string>>(new Set());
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
      
      const nextKeys = new Set<string>();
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
        
        nextKeys.add(key);
        nextIndex.set(key, item.glossaryItemId);
      }
      
      savedGlossaryKeysRef.current = nextKeys;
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

  /**************************
   * `buildCurrentGlossaryItemSaveRequest()`
   * -- Helper to construct glossary item save request data for the current annotation
   **************************/
  const buildCurrentGlossaryItemSaveRequest = useCallback(
    (): GlossaryItemSaveRequest | null =>
      buildGlossaryItemSaveRequest({
        session,
        defineData,
        explainData,
        documentId,
        pageId,
        lockedTargetIndex,
        logicalSrcLang,
        logicalTgtLang,
        isSwapped,
      }),
    [
      session,
      defineData,
      explainData,
      documentId,
      pageId,
      lockedTargetIndex,
      logicalSrcLang,
      logicalTgtLang,
      isSwapped,
    ]
  );

  const onToggleBookmark = useCallback(() => {
    const key = activeKey.current;
    const payload = buildCurrentGlossaryItemSaveRequest();
    if (!key || !payload || !savedGlossaryKeysLoadedRef.current) return;
    const pending = pendingBookmarks.current;
    const desired = !(pending.get(key)?.desired ?? savedGlossaryKeysRef.current.has(key));
    setIsBookmarked(desired);

    const task = (pending.get(key)?.task ?? Promise.resolve()).then(async () => {
      const index = savedGlossaryIndexRef.current;
      const id = index.get(key);
      if (desired && id == null) {
        const saved = await saveGlossaryItem(payload);
        index.set(key, saved.glossaryItemId);
        savedGlossaryKeysRef.current.add(key);
        const [beforeWord, afterWord] = savedMessage.split("{word}");
        const word = createElement(
          "span",
          { className: `${readerFonts[readerFont].className} font-bold` },
          payload.definition.form,
        );
        const message = createElement("span", { className: "font-normal" }, beforeWord, word, afterWord);
        toast.success(message, { id: key });
      } else if (!desired && id != null) {
        await deleteGlossaryItem(id);
        index.delete(key);
        savedGlossaryKeysRef.current.delete(key);
        toast.dismiss(key);
      }
    }).catch(error => console.error(error)).finally(() => {
      if (pending.get(key)?.task !== task) return;
      pending.delete(key);
      if (activeKey.current === key) setIsBookmarked(savedGlossaryKeysRef.current.has(key));
    });
    pending.set(key, { desired, task });
  }, [buildCurrentGlossaryItemSaveRequest, readerFont, savedMessage]);

  /**************************
   * `onTargetWordClick()`
   * -- Lock the aligned selection and load the annotation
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
      setExplanationLoading(true);

      // -------------------------
      // 1) Check annotation cache
      // -------------------------
      const key = pageWordKey(tgtIdx);
      activeKey.current = key;

      // -------------------------
      // Hydrate bookmarks from DB
      // -------------------------
      const updateBookmark = () => {
        if (annotateReqIdRef.current === reqId) {
          setIsBookmarked(pendingBookmarks.current.get(key)?.desired ?? savedGlossaryKeysRef.current.has(key));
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

      const contentKey = JSON.stringify([logicalSrcLang, key]);
      const cached = annotationCacheRef.current.get(contentKey);
      if (cached) {
        setDefineData(cached.defineData);
        setExplainData(cached.explainData);

        setExplanationLoading(false);
        return;
      }

      // -------------------------
      // 2) Make annotate request
      // -------------------------
      try {
        const res = await annotate(
          makeAnnotateArgs({ session, srcLang, tgtLang, tgtIdx, isSwapped }),
          preview => {
            if (annotateReqIdRef.current === reqId) setDefineData(preview);
          },
        );

        if (annotateReqIdRef.current !== reqId) return;

        const { explainData, defineData } = toAnnotateEntries(res);
        
        // Cache annotation
        annotationCacheRef.current.set(contentKey, {
          defineData,
          explainData,
        });

        setExplainData(explainData);
        setDefineData(defineData);

      } catch (e) {
        if (annotateReqIdRef.current !== reqId) return;
        console.error(e);
        // Keep any dictionary fields already displayed.

      } finally {
        if (annotateReqIdRef.current === reqId) setExplanationLoading(false);
      }
    },
    [
      session,
      popoverOpen,
      lockedTargetIndex,
      srcLang,
      tgtLang,
      isSwapped,
      ensureSavedGlossaryKeysLoaded,
      pageWordKey,
      logicalTargetToSource,
      documentId,
      logicalSrcLang,
      logicalTgtLang,
    ]
  );

  return {
    popoverOpen,
    anchorEl,
    onPopoverOpenChange,

    lockedTargetIndex,
    lockedSourceIndices,

    explanationLoading,
    explainData,
    defineData,

    isBookmarked,
    onToggleBookmark,

    onTargetWordClick,
  };
}
