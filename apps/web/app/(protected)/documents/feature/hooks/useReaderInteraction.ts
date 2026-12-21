"use client";

import { readerHover } from "../lib/readerHover";
import { useCallback, useMemo } from "react";

import type { ReaderSession } from "../types/readerSession";
import type { DefineEntry, ExplainEntry } from "../components/Annotate/AnnotateCard";

import { useAnnotatePopover } from "./useAnnotatePopover";
import { useSourceRevealNav } from "./useSourceRevealNav";

export type ReaderInteraction = {
  // Source / target highlighting
  hover: ReturnType<typeof readerHover>;
  sourceHighlightIndices: number[];
  targetHighlightIndices: number[];
  selectedIndex: number | null;
  selectedSourceIndices: number[];
  onSourceHover: (idx: number | null) => void;
  onTargetHover: (idx: number | null) => void;

  // Annotation Popover
  onTargetWordClick: (i: number, el: HTMLElement) => void;

  popoverOpen: boolean;
  anchorEl: HTMLElement | null;
  onPopoverOpenChange: (open: boolean) => void;

  explanationLoading: boolean;
  explanationError: boolean;
  onExplain: () => void;
  explainData: ExplainEntry | null;
  defineData: DefineEntry | null;

  // Glossary bookmarking
  isBookmarked: boolean | null;
  retryBookmark?: () => void;
  onBookmarkTarget?: (index: number | null) => void;
  onToggleBookmark: () => void;

  // Source reveal navigation
  navSentId: number;
  navParId: number;
  revealPrev: (mode: "sentence" | "paragraph") => void;
  revealNext: (mode: "sentence" | "paragraph") => void;
};

type UseReaderInteractionArgs = {
  session: ReaderSession | null;
  isSwapped: boolean;

  // text IDs
  documentId: number | null;
  pageId: number | null;

  // for /api/annotate
  srcLang: string;
  tgtLang: string;

  // blur behavior
  sourceBlurEnabled: boolean;
  blurredSource: Set<number>;
  setBlurredSource: (
    updater: Set<number> | ((prev: Set<number>) => Set<number>)
  ) => void;

  // UI cache (functional updater)
  updateCachedUi: (
    nextUi:
      | ReaderSession["ui"]
      | ((prev: ReaderSession["ui"]) => ReaderSession["ui"])
  ) => void;
};

export function useReaderInteraction({
  session,
  isSwapped,
  documentId,
  pageId,
  srcLang,
  tgtLang,
  sourceBlurEnabled,
  blurredSource,
  setBlurredSource,
  updateCachedUi,
}: UseReaderInteractionArgs): ReaderInteraction {
  // -------------------------
  // Hover state
  // -------------------------
  const alignment = session?.alignment;
  const hover = useMemo(() => readerHover(alignment, isSwapped), [alignment, isSwapped]);

  // -------------------------
  // Source reveal navigation state
  // -------------------------
  const navSentId = session?.ui.navSentId ?? -1;
  const navParId = session?.ui.navParId ?? -1;

  const setNavSentId = useCallback(
    (v: number) => {
      updateCachedUi((prevUi) => ({ ...prevUi, navSentId: v }));
    },
    [updateCachedUi]
  );

  const setNavParId = useCallback(
    (v: number) => {
      updateCachedUi((prevUi) => ({ ...prevUi, navParId: v }));
    },
    [updateCachedUi]
  );

  // Source reveal navigation hook
  const { prev, next } = useSourceRevealNav({
    session,
    isSwapped,
    sourceBlurEnabled,
    blurredSource,
    setBlurredSource,
    navSentId,
    setNavSentId,
    navParId,
    setNavParId,
  });

  // -------------------------
  // Annotation Popover hook
  // -------------------------
  const pop = useAnnotatePopover({
    session,
    documentId,
    pageId,
    isSwapped,
    srcLang,
    tgtLang,
  });

  // -------------------------
  return {
    hover,
    sourceHighlightIndices: [],
    targetHighlightIndices: [],
    selectedIndex: pop.lockedTargetIndex,
    selectedSourceIndices: pop.lockedSourceIndices,
    onSourceHover: hover.onSourceHover,
    onTargetHover: hover.onTargetHover,
    
    // Annotation Popover
    onTargetWordClick: pop.onTargetWordClick,

    popoverOpen: pop.popoverOpen,
    anchorEl: pop.anchorEl,
    onPopoverOpenChange: pop.onPopoverOpenChange,

    explanationLoading: pop.explanationLoading,
    explanationError: pop.explanationError,
    onExplain: pop.onExplain,
    explainData: pop.explainData,
    defineData: pop.defineData,

    // Glossary bookmarking
    isBookmarked: pop.isBookmarked,
    retryBookmark: pop.retryBookmark,
    onBookmarkTarget: pop.onBookmarkTarget,
    onToggleBookmark: pop.onToggleBookmark,

    // Source reveal navigation
    navSentId,
    navParId,
    revealPrev: prev,
    revealNext: next,
  };
}
