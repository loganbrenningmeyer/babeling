"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";
import { AnimatePresence } from "framer-motion";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { ChevronDown, Opacity, RefreshCw, ChevronLeft, ChevronRight, Book, Brain, Repeat, SquareChevronRight, SquareChevronLeft } from "lucide-react";

import type { LoadedDocumentImage, SavedPage } from "../types/document";
import type { TranslateResponse } from "../types/translate";
import type { ReaderSession } from "../types/readerSession";
import { blurScopes, blurSettings, type BlurMode } from "../types/blur";
import {
  LangLabels,
  toUiLang,
  type UiLang,
  type messages,
} from "@/app/i18n/messages";

import { ParagraphGrid, type ReaderPane } from "@/app/(protected)/documents/feature/components/Reader/ParagraphGrid";
import layout from "./Reader/ReaderLayout.module.css";
import { StageProgress } from "@/app/components/StageProgress";
import { TextSurface } from "@/app/components/TextSurface";
import { TextSkeleton } from "@/app/(protected)/documents/feature/components/Reader/TextSkeleton";
import { AnchoredPopover } from "@/app/(protected)/documents/feature/components/Annotate/AnchoredPopover";
import { MobileLookup } from "./Annotate/MobileLookup";
import { ExplainSkeleton } from "@/app/(protected)/documents/feature/components/Annotate/AnnotateSkeleton";
import {
  AnnotateCard,
  type DefineEntry,
  type ExplainEntry,
} from "@/app/(protected)/documents/feature/components/Annotate/AnnotateCard";
import { ScopeSlider } from "./Reader/ScopeSlider";
import type { ObserveDefinitionPassage } from "./HoverText/useSpokenPassage";
import { ListenControl, ListenSettings } from "./Pronounce/ListenControl";
import { DefinitionPlayback } from "./Pronounce/DefinitionPlayback";
import { usePronunciation } from "@/app/hooks/usePronunciation";
import { LANG_COLOR_BY_CODE } from "@/types/langs";

const listenScopeKey = "babeling.listenScope";
const mobileReaderQuery = "(width < 48rem)";
const isMobileReader = () => window.matchMedia(mobileReaderQuery).matches;

const paneIcons = {
  study: { open: SquareChevronRight, close: SquareChevronLeft },
  help: { open: SquareChevronLeft, close: SquareChevronRight },
};

const readerSteps = ["translating", "aligning"] as const;

export type ReaderMsgs = (typeof messages)[UiLang]["reader"];

type ReaderShellProps = {
  srcLang: string;
  srcLangReady: boolean;
  tgtLang: string;
  langLabels: LangLabels;
  isSwapped: boolean;
  expandedPane: ReaderPane | null;
  setExpandedPane: (pane: ReaderPane | null) => void;
  onSwapSides: () => void;

  documentId: number | null;
  currentPage: SavedPage | null;
  documentImages: LoadedDocumentImage[];

  session: ReaderSession | null;
  loading: boolean;
  activeStep: (typeof readerSteps)[number] | "complete" | null;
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

    hoveredReferenceIndex: number | null;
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
  expandedPane,
  setExpandedPane,
  onSwapSides,
  documentId,
  currentPage,
  documentImages,
  session,
  translation,
  activeStep,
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
  const originalPane = { lang: srcLang, label: langLabels[toUiLang(srcLang)], colors: srcLangColors };
  const translatedPane = { lang: tgtLang, label: langLabels[toUiLang(tgtLang)], colors: tgtLangColors };
  const studyPane = isSwapped ? originalPane : translatedPane;
  const helpPane = isSwapped ? translatedPane : originalPane;
  const annotateTgtLang = studyPane.lang;
  const listenPane = expandedPane ?? "study";
  const spokenPane = listenPane === "help" ? helpPane : studyPane;
  const blurHelp = sourceBlurEnabled && expandedPane !== "help";

  const subscribeToViewport = useCallback((notify: () => void) => {
    const mobile = window.matchMedia(mobileReaderQuery);
    const restorePairedView = () => {
      if (mobile.matches) setExpandedPane(null);
      notify();
    };
    mobile.addEventListener("change", restorePairedView);
    return () => mobile.removeEventListener("change", restorePairedView);
  }, [setExpandedPane]);
  const mobileReader = useSyncExternalStore(subscribeToViewport, isMobileReader, () => false);

  const [referenceCollapsed, setReferenceCollapsed] = useState(false);
  const passageRef = useRef<HTMLDivElement>(null);
  const scrollAnchor = useRef<{ scroller: HTMLElement; row: HTMLElement; offset: number } | null>(null);

  function toggleReference() {
    const scroller = passageRef.current?.querySelector<HTMLElement>("[data-reader-scroll]");
    if (scroller && scroller.scrollTop > 0) {
      const top = scroller.getBoundingClientRect().top;
      for (const row of scroller.querySelectorAll<HTMLElement>("[data-reading-row]")) {
        const bounds = row.getBoundingClientRect();
        if (bounds.bottom <= top) continue;
        // If the reference fills the viewport, bring its matching study paragraph into view.
        const study = row.firstElementChild?.getBoundingClientRect();
        const offset = !referenceCollapsed && study && study.bottom <= top ? 0 : bounds.top - top;
        scrollAnchor.current = { scroller, row, offset };
        break;
      }
    }
    interaction.onPopoverOpenChange(false);
    setReferenceCollapsed(collapsed => !collapsed);
  }

  useLayoutEffect(() => {
    const anchor = scrollAnchor.current;
    if (!anchor) return;
    scrollAnchor.current = null;
    const { scroller, row, offset } = anchor;
    scroller.scrollTop += row.getBoundingClientRect().top - scroller.getBoundingClientRect().top - offset;
  }, [referenceCollapsed]);

  const [definitionWord, setDefinitionWord] = useState<{ index: number; observe: ObserveDefinitionPassage }>();
  const [listenEnabled, setListenEnabled] = useState(false);
  const [listenScope, setListenScope] = useState<BlurMode>(() => {
    try {
      const saved = window.localStorage.getItem(listenScopeKey);
      return blurScopes.find(scope => scope === saved) ?? "sentence";
    } catch {
      return "sentence";
    }
  });
  const player = usePronunciation();
  const { play, stop, loading: audioLoading, error: audioError } = player;
  useEffect(() => {
    stop();
  }, [documentId, currentPage?.id, annotateTgtLang, expandedPane, loading, stop]);

  function changeListenScope(scope: BlurMode) {
    if (listenEnabled) stop();
    setListenScope(scope);
    try {
      window.localStorage.setItem(listenScopeKey, scope);
    } catch {
      // The selection still applies for this reader session.
    }
  }

  function enableListen(enabled: boolean) {
    setListenEnabled(enabled);
    if (!enabled || player.activeKey !== null) stop();
    if (enabled) interaction.onPopoverOpenChange(false);
  }

  const [hoveredHalf, setHoveredHalf] = useState<ReaderPane | null>(null);
  const switchLabel = expandedPane
    ? `${msgs.general.expandText} · ${expandedPane === "study" ? helpPane.label : studyPane.label}`
    : msgs.footer.swapSourceTarget;
  const headerRef = useRef<HTMLDivElement>(null);
  const studyTagRef = useRef<HTMLSpanElement>(null);
  const helpTagRef = useRef<HTMLSpanElement>(null);

  useLayoutEffect(() => {
    const header = headerRef.current;
    const study = studyTagRef.current;
    const help = helpTagRef.current;
    if (!header || !study || !help) return;

    // Localized tag widths determine where the flip button docks.
    const measure = () => {
      header.style.setProperty("--study-tag-half", `${study.getBoundingClientRect().width / 2}px`);
      header.style.setProperty("--help-tag-half", `${help.getBoundingClientRect().width / 2}px`);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(study);
    observer.observe(help);
    return () => observer.disconnect();
  }, [srcLangReady]);

  const swapButton = (
    <Button
      type="button"
      variant="outline"
      size="icon-sm"
      onClick={() => {
        if (expandedPane) {
          interaction.onPopoverOpenChange(false);
          setExpandedPane(expandedPane === "study" ? "help" : "study");
        } else {
          onSwapSides();
        }
      }}
      disabled={!srcLangReady}
      title={switchLabel}
      className={`
        ${layout.flip} absolute z-10 rounded-full
        border-border/80 bg-background dark:bg-background
        cursor-pointer text-muted-foreground shadow-sm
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

  function renderTag(side: ReaderPane) {
    const pane = side === "study" ? studyPane : helpPane;
    const tagColors = side === "help"
      ? `bg-transparent text-muted-foreground saturate-50 ${pane.colors.border}`
      : `${pane.colors.bg} ${pane.colors.text} ${pane.colors.border}`;
    const tagClassName = `rounded-md border px-2 py-1 leading-snug ${tagColors}`;
    const referenceAction = referenceCollapsed ? msgs.general.showReference : msgs.general.hideReference;
    const tagRef = side === "study" ? studyTagRef : helpTagRef;
    return (
      <div className={layout.tagSlot} inert={expandedPane !== null && expandedPane !== side}>
        {srcLangReady ? (
          <span ref={tagRef} className={`truncate ${tagClassName} ${side === "help" ? layout.referenceLabel : ""}`}>
            {pane.label}
          </span>
        ) : (
          <span ref={tagRef} className="h-[30px] w-16 max-w-full animate-pulse rounded-md border border-border bg-muted" />
        )}
        {side === "help" && srcLangReady && (
          <button
            type="button"
            aria-expanded={!referenceCollapsed}
            aria-label={`${referenceAction} · ${pane.label}`}
            title={referenceAction}
            onClick={toggleReference}
            className={`hidden min-w-0 cursor-pointer items-center gap-1 focus-visible:outline-2 focus-visible:outline-ring max-md:inline-flex pointer-events-auto ${tagClassName}`}
          >
            <span className="truncate">{pane.label}</span>
            <ChevronDown aria-hidden="true" className={`${layout.disclosureChevron} size-3.5 shrink-0`} />
          </button>
        )}
        {side === listenPane && (
          <Popover>
            <ListenControl
              enabled={listenEnabled} disabled={!session || loading}
              msgs={msgs.listen} loading={audioLoading}
              onToggle={() => enableListen(!listenEnabled)}
            />
            {session && !loading && (
              <ListenSettings
                scope={listenScope} msgs={msgs.listen} labels={msgs.blurModeToggle}
                badgeClassName={`${pane.colors.bg} ${pane.colors.text} ${pane.colors.border}`}
                onScopeChange={changeListenScope}
              />
            )}
          </Popover>
        )}
      </div>
    );
  }

  const reader = (
    <div className="h-full flex flex-col overflow-hidden">
      <TextSurface className="flex-1 min-h-0 flex flex-col overflow-hidden">
        <div
          data-reference-collapsed={referenceCollapsed || undefined}
          data-expanded={expandedPane ?? undefined}
          className={`${layout.reader} relative flex-1 min-h-0 flex flex-col overflow-hidden border-b`}
        >
          <div
            aria-hidden="true"
            className={`${layout.divider} pointer-events-none absolute inset-y-0 border-l border-border/60`}
          />
          {/* -------------------------
           * Source / Study Language Headers
           * ------------------------- */}
          <div ref={headerRef} className={`${layout.header} relative shrink-0 border-b py-2 text-[16px] font-medium font-ui leading-none text-foreground/90`}>
            {renderTag("study")}
            {swapButton}
            {renderTag("help")}
          </div>

          {/* -------------------------
           * [Source] | [Target] ParagraphGrid
           * ------------------------- */}
          <div
            className="relative flex flex-col flex-1 min-w-0 min-h-0 overflow-hidden"
            onPointerMove={(event) => {
              if (event.pointerType === "touch") return;
              const bounds = event.currentTarget.getBoundingClientRect();
              setHoveredHalf(event.clientX < bounds.left + bounds.width / 2 ? "study" : "help");
            }}
            onPointerLeave={() => setHoveredHalf(null)}
          >
            <div className={`${layout.expandControls} pointer-events-none absolute inset-x-0 top-0 flex justify-between`}>
              {(["study", "help"] as const).map((side) => {
                if (expandedPane === side) return null;
                const closed = expandedPane !== null;
                const pane = side === "study" ? studyPane : helpPane;
                const label = `${closed ? msgs.general.openPanel : msgs.general.closePanel} · ${pane.label}`;
                const Icon = closed ? paneIcons[side].open : paneIcons[side].close;
                const otherSide = side === "study" ? "help" : "study";
                return (
                  <Button
                    key={side}
                    type="button"
                    size="icon-sm"
                    variant="ghost"
                    title={label}
                    aria-label={label}
                    aria-expanded={!closed}
                    className={`group m-2 cursor-pointer ${side === "help" ? "ml-auto" : ""} bg-transparent hover:bg-transparent dark:hover:bg-transparent focus-visible:pointer-events-auto focus-visible:opacity-100 [@media(hover:none)]:pointer-events-auto [@media(hover:none)]:opacity-100 ${closed || hoveredHalf === side ? "pointer-events-auto opacity-100" : "pointer-events-none opacity-0"}`}
                    onClick={() => {
                      interaction.onPopoverOpenChange(false);
                      setExpandedPane(closed ? null : otherSide);
                    }}
                  >
                    <Icon aria-hidden="true" className="size-[18px] text-muted-foreground motion-safe:transition-transform motion-safe:group-hover:scale-110" />
                  </Button>
                );
              })}
            </div>
            {/* -------------------------
            //* Loading Skeleton || Translation Preview || ParagraphGrid
            //* ------------------------- */}
            <div ref={passageRef} className="min-h-0 flex-1" onClickCapture={event => {
              if (mobileReader && interaction.popoverOpen) {
                event.stopPropagation();
                interaction.onPopoverOpenChange(false);
              }
            }}>
              {loading ? (
                <TextSkeleton
                  studyBorder={studyPane.colors.border}
                  helpBorder={helpPane.colors.border}
                  blurHelp={blurHelp}
                  expandedPane={expandedPane}
                />
              ) : (
                <ParagraphGrid
                  className="text-[18px] leading-[1.7]"
                  key={`${currentPage?.id}|${tgtLang}`}
                  session={session}
                  sourceText={currentPage?.srcText ?? ""}
                  hideHelp={blurHelp}
                  translation={translation}
                  documentId={documentId ?? 0}
                  pageBlocks={currentPage?.blocks ?? []}
                  documentImages={documentImages}
                  blurMode={blurMode}
                  blurredSource={interaction.blurredSource}
                  setBlurredSource={interaction.setBlurredSource}
                  hoveredReferenceIndex={mobileReader || expandedPane ? null : interaction.hoveredReferenceIndex}
                  sourceHighlightIndices={interaction.sourceHighlightIndices}
                  targetHighlightIndices={interaction.targetHighlightIndices}
                  studyBorderClassName={studyPane.colors.border}
                  helpBorderClassName={helpPane.colors.border}
                  sourceHighlightClassName={helpPane.colors.highlight}
                  targetHighlightClassName={studyPane.colors.highlight}
                  isSwapped={isSwapped}
                  onSourceHover={interaction.onSourceHover}
                  onTargetHover={interaction.onTargetHover}
                  onTargetWordClick={(index, word, observe) => {
                    setDefinitionWord({ index, observe });
                    interaction.onTargetWordClick(index, word);
                  }}
                  lookupOpen={interaction.popoverOpen}
                  listenScope={listenEnabled ? listenScope : null}
                  onListen={(text, observe) => { void play(text, spokenPane.lang, observe); }}
                  expandedPane={expandedPane}
                />
              )}
            </div>
            <AnimatePresence>
              {mobileReader && interaction.popoverOpen && interaction.anchorEl && (
                <MobileLookup
                  observePassage={definitionWord?.observe}
                  anchor={interaction.anchorEl}
                  loading={interaction.explanationLoading || !session}
                  defineData={interaction.defineData}
                  explainData={interaction.explainData}
                  tgtLang={annotateTgtLang}
                  isBookmarked={interaction.isBookmarked}
                  onToggleBookmark={interaction.onToggleBookmark}
                  onOpenChange={interaction.onPopoverOpenChange}
                />
              )}
            </AnimatePresence>
          </div>
          <div role="status" aria-atomic="true" className="pointer-events-none absolute bottom-3 right-3 z-20">
            {audioError && listenEnabled && (
              <p className="rounded-lg border bg-popover px-3 py-2 text-sm text-popover-foreground shadow-sm">{audioError === "busy" ? msgs.listen.busy : msgs.listen.error}</p>
            )}
            {activeStep && (
              <StageProgress
                key={`${currentPage?.id}|${tgtLang}`}
                steps={readerSteps}
                variant="reader"
                current={activeStep}
                labels={msgs.footer}
                className="rounded-xl border bg-popover px-3 py-2 text-popover-foreground shadow-md"
              />
            )}
          </div>
        </div>

        {/* -------------------------
         * Footer
         * ------------------------- */}
        <div className={`${layout.footer} shrink-0 border-t px-2 py-1 md:px-4 md:py-3`}>
          <div className="flex items-center justify-between gap-1 md:grid md:grid-cols-[auto_1fr_auto_1fr_auto] md:gap-3">
            {/* -------------------------
             * Previous Page
             * ------------------------- */}
            <Button
              type="button"
              size="icon"
              aria-label={msgs.helpPopover.pageNav.prevPage}
              onClick={onPrevPage}
              disabled={pageIndex <= 0}
              className="
                w-9 md:w-14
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
                aria-label={msgs.footer.practice}
                onClick={onOpenPractice}
                className="size-9 p-0 md:w-auto md:gap-2 md:px-4"
              >
                <Brain className="h-4 w-4" />
                <span className="hidden md:inline">{msgs.footer.practice}</span>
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
              <Book size={14} className="hidden md:inline" />
              <span className="hidden md:inline">{msgs.toc.pageSingleAbbrev}</span> {pageCount > 0 ? pageIndex + 1 : 0} /{" "}
              {pageCount}
            </div>

            {/* <div className="items-center justify-center mx-auto">
              <HelpPopover />
            </div> */}
            {/* -------------------------
            //* Blur-mode toggle
            //* ------------------------- */}
            <Popover>
              <PopoverTrigger asChild>
                <Button type="button" variant="outline" className="gap-1.5 px-2 text-xs md:justify-self-center md:px-4 md:text-sm">
                  <Opacity aria-hidden="true" className="size-3.5" />
                  {msgs.footer.blur}
                </Button>
              </PopoverTrigger>
              <PopoverContent
                aria-label={msgs.footer.blur}
                side="top"
                sideOffset={6}
                collisionPadding={8}
                className="w-48 max-w-[calc(100vw-1rem)] rounded-xl px-4 pb-1 pt-3"
              >
                <ScopeSlider
                  scopes={blurSettings}
                  value={sourceBlurEnabled ? blurMode : "none"}
                  name={msgs.footer.blur}
                  badgeClassName={`${helpPane.colors.bg} ${helpPane.colors.text} ${helpPane.colors.border}`}
                  labels={msgs.footer.blurSettings}
                  onChange={setting => {
                    onSourceBlurEnabledChange(setting !== "none");
                    if (setting !== "none") onBlurModeChange(setting);
                  }}
                />
              </PopoverContent>
            </Popover>
            {/* -------------------------
            //* Next page
            //* ------------------------- */}
            <Button
              type="button"
              size="icon"
              aria-label={msgs.helpPopover.pageNav.nextPage}
              onClick={onNextPage}
              disabled={pageIndex >= pageCount - 1}
              className="
                w-9 md:w-14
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
        open={!mobileReader && interaction.popoverOpen}
        onOpenChange={interaction.onPopoverOpenChange}
        anchorEl={interaction.anchorEl}
      >
        {interaction.explanationLoading || !session ? (
          <ExplainSkeleton />
        ) : (
          <AnnotateCard
            observePassage={definitionWord?.observe}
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

  return (
    <DefinitionPlayback.Provider value={{ player, wordIndex: definitionWord?.index }}>
      {reader}
    </DefinitionPlayback.Provider>
  );
}
