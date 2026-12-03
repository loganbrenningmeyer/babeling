"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { RefreshCw, ChevronLeft, ChevronRight, Book, Brain, Repeat, Maximize, Minimize } from "lucide-react";

import type { LoadedDocumentImage, SavedPage } from "../types/document";
import type { TranslateResponse } from "../types/translate";
import type { ReaderSession } from "../types/readerSession";
import type { BlurMode } from "@/app/(protected)/documents/feature/components/SourceBlur/BlurModeToggle";
import {
  LangLabels,
  toUiLang,
  type UiLang,
  type messages,
} from "@/app/i18n/messages";

import { ParagraphGrid, type ReaderPane } from "@/app/(protected)/documents/feature/components/Reader/ParagraphGrid";
import { TextSurface } from "@/app/components/TextSurface";
import { TextSkeleton } from "@/app/(protected)/documents/feature/components/Reader/TextSkeleton";
import { AnchoredPopover } from "@/app/(protected)/documents/feature/components/Annotate/AnchoredPopover";
import { ExplainSkeleton } from "@/app/(protected)/documents/feature/components/Annotate/AnnotateSkeleton";
import {
  AnnotateCard,
  type DefineEntry,
  type ExplainEntry,
} from "@/app/(protected)/documents/feature/components/Annotate/AnnotateCard";
import { SourceBlurButton } from "@/app/(protected)/documents/feature/components/SourceBlur/SourceBlurButton";
import { BlurModeToggle } from "@/app/(protected)/documents/feature/components/SourceBlur/BlurModeToggle";
import { LANG_COLOR_BY_CODE } from "@/types/langs";

export type ReaderMsgs = (typeof messages)[UiLang]["reader"];

type ReaderShellProps = {
  srcLang: string;
  srcLangReady: boolean;
  tgtLang: string;
  langLabels: LangLabels;
  isSwapped: boolean;
  onSwapSides: () => void;
  savingDirection: boolean;

  documentId: number | null;
  currentPage: SavedPage | null;
  documentImages: LoadedDocumentImage[];

  session: ReaderSession | null;
  loading: boolean;
  aligning: boolean;
  translation: TranslateResponse | null;

  pageIndex: number;
  pageCount: number;
  onRetranslate: () => void;
  refreshing: boolean;
  canRetranslate: boolean;
  onPrevPage: () => void;
  onNextPage: () => void;
  onOpenPractice: () => void;

  // Blur-mode UI
  blurMode: BlurMode;
  onBlurModeChange: (m: BlurMode) => void;

  // Show / hide original
  sourceBlurEnabled: boolean;
  onSourceBlurEnabledChange: (v: boolean) => void;

  interaction: {
    // ParagraphGrid
    blurredSource: Set<number>;
    setBlurredSource: (
      updater: Set<number> | ((prev: Set<number>) => Set<number>)
    ) => void;

    sourceHighlightIndices: number[];
    targetHighlightIndices: number[];

    onSourceHover: (idx: number | null) => void;
    onTargetHover: (idx: number | null) => void;
    onTargetWordClick: (i: number, el: HTMLElement) => void;
    targetDisabled: boolean;

    // Popover
    popoverOpen: boolean;
    anchorEl: HTMLElement | null;
    onPopoverOpenChange: (open: boolean) => void;

    // Annotate Card
    explanationLoading: boolean;
    explainData: ExplainEntry | null;
    defineData: DefineEntry | null;
    isBookmarked: boolean;
    onToggleBookmark: () => void;
  };

  // UI language messages
  msgs: ReaderMsgs;
};

export function ReaderShell({
  srcLang,
  srcLangReady,
  tgtLang,
  langLabels,
  isSwapped,
  onSwapSides,
  savingDirection,
  documentId,
  currentPage,
  documentImages,
  session,
  translation,
  aligning,
  loading,
  pageIndex,
  pageCount,
  onRetranslate, refreshing, canRetranslate,
  onPrevPage,
  onNextPage,
  onOpenPractice,
  blurMode,
  onBlurModeChange,
  sourceBlurEnabled,
  onSourceBlurEnabledChange,
  interaction,
  msgs,
}: ReaderShellProps) {
  const srcLangColors = LANG_COLOR_BY_CODE[toUiLang(srcLang)];
  const tgtLangColors = LANG_COLOR_BY_CODE[toUiLang(tgtLang)];
  // Original / translated describe the stored text. Study / help follow the reader's direction.
  const originalPane = { label: langLabels[toUiLang(srcLang)], colors: srcLangColors };
  const translatedPane = { label: langLabels[toUiLang(tgtLang)], colors: tgtLangColors };
  const studyPane = isSwapped ? originalPane : translatedPane;
  const helpPane = isSwapped ? translatedPane : originalPane;
  const annotateTgtLang = isSwapped ? srcLang : tgtLang;

  const [expandedPane, setExpandedPane] = useState<ReaderPane | null>(null);
  const [hoveredHalf, setHoveredHalf] = useState<ReaderPane | null>(null);
  const hoveredPane = hoveredHalf && (expandedPane ?? hoveredHalf);
  const switchLabel = expandedPane
    ? `${msgs.general.expandText} · ${expandedPane === "study" ? helpPane.label : studyPane.label}`
    : msgs.footer.swapSourceTarget;
  const columns = expandedPane ? "grid-cols-1" : "grid-cols-2";
  const gapAndPad = expandedPane ? "px-4 sm:px-12" : "gap-x-10 px-2 sm:gap-x-16 sm:px-8 lg:gap-x-28 lg:px-14";

  const swapButton = (
    <Button
      type="button"
      variant="outline"
      size="icon"
      onClick={() => {
        if (expandedPane) {
          interaction.onPopoverOpenChange(false);
          setExpandedPane(expandedPane === "study" ? "help" : "study");
        } else {
          onSwapSides();
        }
      }}
      disabled={!srcLangReady || (!expandedPane && savingDirection)}
      title={switchLabel}
      className={`
        absolute ${expandedPane ? "left-full ml-2" : "left-1/2 -translate-x-1/2"} top-1/2 z-10 h-9 w-9
        -translate-y-1/2 rounded-full
        border-border/80 bg-background dark:bg-background
        text-muted-foreground shadow-sm
        transition duration-300 ease-out
        hover:text-foreground
        hover:bg-background dark:hover:bg-background
        hover:rotate-180
        motion-reduce:transition-none
      `}
      aria-label={switchLabel}
    >
      <Repeat className="h-4 w-4" />
    </Button>
  );

  return (
    <div className="h-full flex flex-col overflow-hidden">
      <TextSurface className="flex-1 min-h-0 flex flex-col overflow-hidden">
        <div className="relative flex-1 min-h-0 flex flex-col overflow-hidden border-b">
          <div
            hidden={expandedPane !== null}
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 left-1/2 border-l border-border/60"
          />
          {/* -------------------------
           * Source / Study Language Headers
           * ------------------------- */}
          <div
            className={`
              relative shrink-0 grid ${columns} border-b
              text-[16px] font-medium font-ui
              leading-none text-foreground/90
              ${gapAndPad}
            `}
          >
            {!expandedPane && swapButton}
            {(["study", "help"] as const).map((side) => {
              if (expandedPane && expandedPane !== side) return null;
              const pane = side === "study" ? studyPane : helpPane;
              return (
                <div key={side} className="flex min-w-0 items-center justify-center py-3">
                  <div className="relative inline-flex">
                    {srcLangReady ? (
                      <span className={`rounded-md border px-2 py-1 ${pane.colors.bg} ${pane.colors.text} ${pane.colors.border}`}>
                        {pane.label}
                      </span>
                    ) : (
                      <span className="h-[30px] w-16 animate-pulse rounded-md border border-border bg-muted" />
                    )}
                    {expandedPane && swapButton}
                  </div>
                  {side === "help" && (
                    <SourceBlurButton
                      value={sourceBlurEnabled}
                      onChange={onSourceBlurEnabledChange}
                      showLabel={msgs.general.showHelpText}
                      hideLabel={msgs.general.hideHelpText}
                    />
                  )}
                </div>
              );
            })}
          </div>

          {/* -------------------------
           * [Source] | [Target] ParagraphGrid
           * ------------------------- */}
          <div
            className="relative flex-1 min-w-0 min-h-0 overflow-hidden"
            onPointerMove={(event) => {
              if (event.pointerType === "touch") return;
              const bounds = event.currentTarget.getBoundingClientRect();
              setHoveredHalf(event.clientX < bounds.left + bounds.width / 2 ? "study" : "help");
            }}
            onPointerLeave={() => setHoveredHalf(null)}
          >
            {/* -------------------------
            //* Loading Skeleton || Translation Preview || ParagraphGrid
            //* ------------------------- */}
            <div className="h-full">
              {loading ? (
                <div className="h-full overflow-y-auto overscroll-y-contain no-scrollbar">
                  <div
                    className={`grid min-h-full ${columns} pt-4 pb-8 ${gapAndPad}`}
                  >
                    <div hidden={expandedPane === "help"}>
                      <TextSkeleton />
                    </div>
                    <div hidden={expandedPane === "study"}>
                      <TextSkeleton blurClassName="blur-sm" />
                    </div>
                  </div>
                </div>
              ) : (
                <ParagraphGrid
                  className="text-[18px] leading-[1.7]"
                  key={`${currentPage?.id}|${tgtLang}`}
                  session={session}
                  sourceText={currentPage?.srcText ?? ""}
                  hideHelp={sourceBlurEnabled}
                  translation={translation}
                  documentId={documentId ?? 0}
                  pageBlocks={currentPage?.blocks ?? []}
                  documentImages={documentImages}
                  blurMode={blurMode}
                  blurredSource={
                    sourceBlurEnabled ? interaction.blurredSource : new Set()
                  }
                  setBlurredSource={
                    sourceBlurEnabled ? interaction.setBlurredSource : () => {}
                  }
                  sourceHighlightIndices={interaction.sourceHighlightIndices}
                  targetHighlightIndices={interaction.targetHighlightIndices}
                  sourceHighlightClassName={helpPane.colors.highlight}
                  targetHighlightClassName={studyPane.colors.highlight}
                  isSwapped={isSwapped}
                  onSourceHover={interaction.onSourceHover}
                  onTargetHover={interaction.onTargetHover}
                  onTargetWordClick={interaction.onTargetWordClick}
                  targetDisabled={interaction.targetDisabled}
                  expandedPane={expandedPane}
                  gapAndPad={gapAndPad}
                />
              )}
            </div>
            <div className={`pointer-events-none absolute inset-x-0 top-0 grid ${columns}`}>
              {(["study", "help"] as const).map((side) => {
                if (expandedPane && expandedPane !== side) return null;
                const pane = side === "study" ? studyPane : helpPane;
                const label = expandedPane
                  ? msgs.general.showBothTexts
                  : `${msgs.general.expandText} · ${pane.label}`;
                return (
                  <Button
                    key={side}
                    type="button"
                    size="icon-sm"
                    variant="ghost"
                    title={label}
                    aria-label={label}
                    aria-pressed={expandedPane === side}
                    className={`m-2 ${!expandedPane && side === "study" ? "justify-self-start" : "justify-self-end"} bg-transparent hover:bg-transparent dark:hover:bg-transparent focus-visible:pointer-events-auto focus-visible:opacity-100 [@media(hover:none)]:pointer-events-auto [@media(hover:none)]:opacity-100 ${hoveredPane === side ? "pointer-events-auto opacity-100" : "pointer-events-none opacity-0"}`}
                    onClick={() => {
                      interaction.onPopoverOpenChange(false);
                      setExpandedPane(expandedPane ? null : side);
                    }}
                  >
                    {expandedPane ? <Minimize /> : <Maximize />}
                  </Button>
                );
              })}
            </div>
          </div>
        </div>

        {/* -------------------------
         * Footer
         * ------------------------- */}
        <div className="shrink-0 border-t px-4 py-3">
          <div className="grid grid-cols-[auto_1fr_auto_1fr_auto] items-center gap-3">
            {/* -------------------------
             * Previous Page
             * ------------------------- */}
            <Button
              type="button"
              size="icon"
              onClick={onPrevPage}
              disabled={pageIndex <= 0}
              className="
                w-14
                bg-muted/60
                border border-foreground/20
                text-muted-foreground
                hover:bg-muted
                hover:text-foreground
                transition-colors"
            >
              <ChevronLeft className="h-4 w-4" />
            </Button>
            {/* -------------------------
            //* Practice page
            //* ------------------------- */}
            <div className="inline-flex items-center justify-center">
              <Button
                type="button"
                variant="outline"
                disabled={!session}
                onClick={onOpenPractice}
                className="gap-2"
              >
                <Brain className="h-4 w-4" />
                {msgs.footer.practice}
              </Button>
            </div>
            {/* -------------------------
            //* Page counter / Help popover
            //* ------------------------- */}
            <div className="inline-flex items-center justify-center gap-1 text-sm text-muted-foreground">
              <Button type="button" size="icon-sm" variant="ghost" onClick={onRetranslate}
                disabled={!canRetranslate} aria-label={msgs.footer.retranslatePage} title={msgs.footer.retranslatePage}>
                <RefreshCw size={16} className={refreshing ? "animate-spin" : undefined} />
              </Button>
              <Book size={14} />
              {msgs.toc.pageSingleAbbrev} {pageCount > 0 ? pageIndex + 1 : 0} /{" "}
              {pageCount}
              {aligning && <span role="status" className="text-xs">{msgs.footer.aligning}</span>}
            </div>

            {/* <div className="items-center justify-center mx-auto">
              <HelpPopover />
            </div> */}
            {/* -------------------------
            //* Blur-mode toggle
            //* ------------------------- */}
            <div className="inline-flex items-center justify-center gap-3">
              <span className="text-sm text-muted-foreground">
                {msgs.footer.blur}
              </span>
              <BlurModeToggle value={blurMode} onChange={onBlurModeChange} />
            </div>
            {/* -------------------------
            //* Next page
            //* ------------------------- */}
            <Button
              type="button"
              size="icon"
              onClick={onNextPage}
              disabled={pageIndex >= pageCount - 1}
              className="
                w-14
                bg-muted/60
                border border-foreground/20
                text-muted-foreground
                hover:bg-muted
                hover:text-foreground
                transition-colors
              "
            >
              <ChevronRight className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </TextSurface>

      {/* -------------------------
       * Annotation Popover
       * ------------------------- */}
      <AnchoredPopover
        open={interaction.popoverOpen}
        onOpenChange={interaction.onPopoverOpenChange}
        anchorEl={interaction.anchorEl}
        className="w-[30rem] overflow-visible"
      >
        {interaction.explanationLoading || !session ? (
          <ExplainSkeleton />
        ) : (
          <AnnotateCard
            defineData={interaction.defineData}
            explainData={interaction.explainData}
            tgtLang={annotateTgtLang}
            isBookmarked={interaction.isBookmarked}
            onToggleBookmark={interaction.onToggleBookmark}
          />
        )}
      </AnchoredPopover>
    </div>
  );
}
