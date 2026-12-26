"use client";

import { supportsLanguage } from "@/types/languageOrder";
import { useAuth } from "@clerk/nextjs";
import { useContext, useCallback, useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";
import { useBabelingApp } from "@/app/hooks/useBabelingApp";
import app from "./Reader/AppReader.module.css";
import { AppPageTurns, usePageSwipe } from "./Reader/AppPageTurns";
import { PageTurns } from "@/app/components/PageTurns";
import { ChevronDown, LoaderCircle, Volume2, VolumeOff, Opacity, ScanText, PanelLeftOpen, PanelLeftClose, PanelRightOpen, PanelRightClose } from "lucide-react";

import type { LoadedDocumentImage, SavedPage } from "../types/document";
import type { TranslateResponse } from "../types/translate";
import type { ReaderHover } from "../lib/readerHover";
import type { ReaderSession } from "../types/readerSession";
import { blurScopes, type BlurMode } from "../types/blur";
import {
  LangLabels,
  getLangLabel,
  type UiLang,
  type messages,
} from "@/app/i18n/messages";

import { ParagraphGrid, type ReaderPane } from "@/app/(protected)/documents/feature/components/Reader/ParagraphGrid";
import layout from "./Reader/ReaderLayout.module.css";
import { PassageReveal } from "./Reader/PassageLoading";
import { TextSurface } from "@/app/components/TextSurface";
import { InlineAnnotation } from "./Annotate/InlineAnnotation";
import { DictionaryCard, type DictionaryPage } from "./Annotate/DictionaryCard";
import { useDictionaryPage } from "../hooks/useDictionaryPage";
import { readerFonts } from "@/lib/reader-font";
import type { DefineEntry, ExplainEntry } from "./Annotate/AnnotateCard";
import { ScopeControl } from "@/components/ScopeControl/ScopeControl";
import { cardSelection } from "../lib/cardSelection";
import { headingParts, studySelection } from "../lib/readerUnit";
import { usePreviewVoice } from "./Pronounce/PreviewVoice";
import { useRecordedVoice } from "./Pronounce/RecordedVoice";
import { PlaybackRateSettings } from "./Pronounce/PlaybackRateSettings";
import { japaneseClip } from "@/lib/japaneseClip";
import { DefinitionPlayback } from "./Pronounce/DefinitionPlayback";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { usePronunciation, type ReaderRecording } from "@/app/hooks/usePronunciation";
import { contentCode, LANG_COLOR_BY_CODE, TEXT_LANGS } from "@/types/langs";

import { PdfContext } from "@/app/(protected)/documents/feature/components/Reader/PdfLayout";

import { GuestAccess, intentKey, readIntent } from "@/app/read/guestAccess";
import { guestCopy } from "@/app/read/[book]/guestCopy";
import { toUiLang } from "@/app/i18n/messages";

const listenScopeKey = "babeling.listenScope";
const mobileReaderQuery = "(width < 48rem)";
const isMobileReader = () => window.matchMedia(mobileReaderQuery).matches;

const paneIcons = {
  study: { open: PanelLeftOpen, close: PanelLeftClose },
  help: { open: PanelRightOpen, close: PanelRightClose },
};

export type ReaderMsgs = (typeof messages)[UiLang]["reader"];

type ReaderShellProps = {
  sampleDictionary?: DictionaryPage | null;
  sampleReferenceDictionary?: DictionaryPage | null;
  srcLang: string;
  srcLangReady: boolean;
  tgtLang: string;
  langLabels: LangLabels;
  isSwapped: boolean;
  maximized?: boolean;
  expandedPane: ReaderPane | null;
  setExpandedPane: (pane: ReaderPane | null) => void;
  onSwapSides: () => void;

  catalogBookId?: string | null;
  documentId: number | null;
  currentPage: SavedPage | null;
  documentImages: LoadedDocumentImage[];

  session: ReaderSession | null;
  nextAlignment?: ReaderSession["alignment"];
  loading: boolean;
  checkingSaved: boolean;
  loadingStage: "translating" | "aligning" | null;
  translation: TranslateResponse | null;

  pageIndex: number;
  pageCount: number;
  onSelectPage: (index: number) => void;
  onPrevPage: () => void;
  onNextPage: () => void;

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

    hover?: ReaderHover;
    sourceHighlightIndices: number[];
    targetHighlightIndices: number[];
    selectedIndex: number | null;
    selectedSourceIndices: number[];

    onSourceHover: (idx: number | null) => void;
    onTargetHover: (idx: number | null) => void;
    onTargetWordClick: (i: number, el: HTMLElement) => void;

    // Popover
    popoverOpen: boolean;
    anchorEl: HTMLElement | null;
    onPopoverOpenChange: (open: boolean) => void;

    // Annotate Card
    explanationLoading: boolean;
    explanationError?: boolean;
    onExplain?: () => void;
    explainData: ExplainEntry | null;
    defineData: DefineEntry | null;
    isBookmarked: boolean | null;
    retryBookmark?: () => void;
    onBookmarkTarget?: (index: number | null) => void;
    onToggleBookmark: () => void;
  };

  // UI language messages
  msgs: ReaderMsgs;
};

export function ReaderShell({
  sampleDictionary,
  sampleReferenceDictionary,
  srcLang,
  srcLangReady,
  tgtLang,
  langLabels,
  isSwapped,
  maximized,
  expandedPane,
  setExpandedPane,
  onSwapSides,
  catalogBookId,
  documentId,
  currentPage,
  documentImages,
  session,
  nextAlignment,
  translation,
  checkingSaved,
  loadingStage,
  loading,
  pageIndex,
  pageCount,
  onSelectPage,
  onPrevPage,
  onNextPage,
  blurMode,
  onBlurModeChange,
  sourceBlurEnabled,
  onSourceBlurEnabledChange,
  interaction,
  msgs,
}: ReaderShellProps) {
  const { isSignedIn } = useAuth();
  const guest = useContext(GuestAccess);
  const { readerFont, uiLang } = useUserPreferences();
  const srcLangColors = LANG_COLOR_BY_CODE[contentCode(srcLang)];
  const tgtLangColors = LANG_COLOR_BY_CODE[contentCode(tgtLang)];
  // Original / translated describe the stored text. Study / help follow the reader's direction.
  const originalPane = { lang: srcLang, label: getLangLabel(srcLang, langLabels), colors: srcLangColors };
  const translatedPane = { lang: tgtLang, label: getLangLabel(tgtLang, langLabels), colors: tgtLangColors };
  const studyPane = isSwapped ? originalPane : translatedPane;
  const helpPane = isSwapped ? translatedPane : originalPane;
  const noListening = [srcLang, tgtLang].some(lang => !TEXT_LANGS.includes(contentCode(lang)));
  // Signed-in readers preload the page. Guests look it up when a card opens.
  const dictionary = useDictionaryPage(
    sampleDictionary === undefined && interaction.onExplain && !loading && srcLangReady
      && (!guest || interaction.popoverOpen) ? session?.alignment : undefined,
    isSwapped, studyPane.lang, helpPane.lang, nextAlignment, guest?.dictionaryUrl
  );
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

  const pdf = useContext(PdfContext);
  const [mobileFocus, setMobileFocus] = useState<ReaderPane | null>(pdf || currentPage?.pdfLayoutId ? "study" : null);
  const focusedPane = mobileReader ? mobileFocus : expandedPane;
  const native = useBabelingApp();
  // Keep touch controls anchored even when playback moves to the reference text.
  const fixedControls = mobileReader || native;
  const listenSlot = fixedControls ? "study" : focusedPane ?? "study";
  const canBlur = focusedPane === null;
  const blurHelp = sourceBlurEnabled && canBlur;
  const readerRef = useRef<HTMLDivElement>(null);
  const [listenEnabled, setListenEnabled] = useState(false);
  const scrollAnchor = useRef<{ scroller: HTMLElement; row: HTMLElement; offset: number } | null>(null);

  function rememberPassage(nextFocus?: ReaderPane | null) {
    const scroller = readerRef.current?.querySelector<HTMLElement>("[data-reader-scroll]");
    if (!scroller || scroller.scrollTop === 0) return;
    const top = scroller.getBoundingClientRect().top;
    for (const row of scroller.querySelectorAll<HTMLElement>("[data-reading-row]")) {
      if (row.getBoundingClientRect().bottom <= top) continue;
      let anchor = row;
      let offset = row.getBoundingClientRect().top - top;
      if (mobileReader && nextFocus !== undefined && !row.hasAttribute("data-illustration")) {
        const [study, help] = row.children;
        const visible = [study, help].find(cell => cell.getBoundingClientRect().bottom > top && !cell.hasAttribute("inert"));
        if (visible) {
          anchor = (nextFocus === null ? visible : nextFocus === "study" ? study : help) as HTMLElement;
          offset = anchor === visible ? visible.getBoundingClientRect().top - top : Math.max(0, offset);
        }
      }
      scrollAnchor.current = { scroller, row: anchor, offset };
      break;
    }
  }

  function toggleMobilePane(side: ReaderPane) {
    const other = side === "study" ? "help" : "study";
    const next = mobileFocus === other ? null : other;
    rememberPassage(next);
    interaction.onPopoverOpenChange(false);
    setMobileFocus(next);
  }

  function changeExpandedPane(pane: ReaderPane | null) {
    rememberPassage();
    interaction.onPopoverOpenChange(false);
    setExpandedPane(pane);
  }

  useLayoutEffect(() => {
    const anchor = scrollAnchor.current;
    if (!anchor) return;
    scrollAnchor.current = null;
    const { scroller, row, offset } = anchor;
    if (!row.isConnected) return;

    function restore() {
      const bounds = row.getBoundingClientRect();
      scroller.scrollTop += bounds.top - scroller.getBoundingClientRect().top - Math.max(offset, 1 - bounds.height);
    }
    restore();

    // Earlier paragraphs can rewrap on every frame while the pane changes width.
    const slides = readerRef.current?.getAnimations();
    if (!slides?.length) return;
    let tracking = true;
    const observer = new ResizeObserver(() => { if (tracking) restore(); });
    observer.observe(row);
    for (const cell of row.children) observer.observe(cell);
    const disconnect = () => {
      tracking = false;
      observer.disconnect();
    };
    void Promise.allSettled(slides.map(slide => slide.finished)).then(() => {
      if (tracking) restore();
      disconnect();
    });
    return disconnect;
  }, [focusedPane, isSwapped, pageIndex, listenEnabled]);

  const [definitionIndex, setDefinitionIndex] = useState<number>();
  const [listenScope, setListenScope] = useState<BlurMode>(() => {
    try {
      const saved = window.localStorage.getItem(listenScopeKey);
      return blurScopes.find(scope => scope === saved) ?? "sentence";
    } catch {
      return "sentence";
    }
  });
  const [spokenParagraph, setSpokenParagraph] = useState<number | null>(null);
  const studyEntries = sampleDictionary === undefined ? dictionary.entries : sampleDictionary;
  // Word listening needs the sense at this occurrence, even in an expanded reference pane.
  const referenceDictionary = useDictionaryPage(
    sampleReferenceDictionary === undefined && !guest && listenEnabled && listenScope === "word"
      && helpPane.lang === "ar" && !loading ? session?.alignment : undefined,
    !isSwapped, helpPane.lang, studyPane.lang
  );
  const player = usePronunciation();
  const { play, stop, loading: audioLoading, error: audioError } = player;
  // Definition clips use compound keys. Only Listen uses a language as its key.
  const speakingLanguage = player.activeKey === srcLang || player.activeKey === tgtLang ? player.activeKey : null;
  const previewEnabled = process.env.NODE_ENV === "development" && process.env.NEXT_PUBLIC_MFA_READER === "1" && !!catalogBookId;
  const previewVoice = usePreviewVoice(previewEnabled, stop);
  const recordedVoice = useRecordedVoice(catalogBookId ?? undefined, !guest && !previewEnabled, stop);
  const recordingOf = (lang: string, scope: BlurMode, tokens: [number, number]): ReaderRecording | undefined => {
    const voice = recordedVoice.choice(lang);
    return voice !== undefined && catalogBookId && currentPage
      ? { book: catalogBookId, page: currentPage.pageNumber, scope, tokens, voice: voice || undefined } : undefined;
  };
  const listenTarget = focusedPane === "help" ? helpPane : studyPane;
  useEffect(() => {
    stop();
  }, [documentId, currentPage?.id, srcLang, tgtLang, stop]);
  useEffect(() => {
    if (focusedPane && speakingLanguage && speakingLanguage !== listenTarget.lang) stop();
  }, [focusedPane, speakingLanguage, listenTarget.lang, stop]);

  // Run a guest's requested explanation once the reopened card has its word.
  const [explainAfterResume, setExplainAfterResume] = useState<number>();
  const { popoverOpen, selectedIndex, onExplain } = interaction;
  useEffect(() => {
    // A phrase can change the card's selection when its dictionary arrives, so wait for it.
    if (explainAfterResume === undefined || !popoverOpen || selectedIndex !== explainAfterResume
        || studyEntries === undefined) return;
    setExplainAfterResume(undefined);
    onExplain?.();
  }, [explainAfterResume, popoverOpen, selectedIndex, onExplain, studyEntries]);

  useEffect(() => {
    if (guest || loading || !session || !documentId || !currentPage) return;
    const url = new URL(window.location.href);
    const intent = readIntent(url.searchParams.get("resume"));
    if (!intent || intent.documentId !== documentId || intent.pageId !== currentPage.id || intent.reference !== tgtLang) return;
    const action = intent.action;
    if ("swapped" in action && action.swapped !== isSwapped) return;
    const frame = requestAnimationFrame(() => {
      try { sessionStorage.removeItem(intentKey); } catch { /* The URL also clears the intent. */ }
      url.searchParams.delete("resume");
      window.history.replaceState(window.history.state, "", url);
      if (action.kind === "definition" || action.kind === "explain") {
        const word = readerRef.current?.querySelector<HTMLElement>(`[data-study-index="${action.index}"]`);
        word?.scrollIntoView({block:"nearest"});
        word?.click();
        if (action.kind === "explain") setExplainAfterResume(action.index);
      } else if (action.kind === "pronunciation") {
        setListenEnabled(true);
        setSpokenParagraph(null);
        void play(action.text, action.language, undefined, action.language);
      }
    });
    return () => cancelAnimationFrame(frame);
  }, [guest, loading, session, documentId, currentPage, tgtLang, isSwapped, play]);

  function changeListenScope(scope: BlurMode) {
    setListenScope(scope);
    if (!isSignedIn) return;
    try {
      window.localStorage.setItem(listenScopeKey, scope);
    } catch {
      // The selection still applies for this reader session.
    }
  }

  function enableListen(enabled: boolean) {
    // WebKit can shift the scroller when Listen replaces the visible word nodes.
    rememberPassage();
    setListenEnabled(enabled);
    if (!enabled) stop();
    if (enabled) interaction.onPopoverOpenChange(false);
  }

  const swapRef = useRef<HTMLButtonElement>(null);
  const singlePane = expandedPane !== null;
  const previousSinglePane = useRef(singlePane);
  const swapFade = useRef<Animation | null>(null);
  useLayoutEffect(() => {
    if (previousSinglePane.current === singlePane) return;
    previousSinglePane.current = singlePane;
    const button = swapRef.current;
    if (!button) return;
    const opacity = getComputedStyle(button).opacity;
    swapFade.current?.cancel();
    if (!window.matchMedia("(min-width: 48rem) and (prefers-reduced-motion: no-preference)").matches) return;

    // CSS moves the button during the transparent middle of the pane transition.
    swapFade.current = button.animate([
      { opacity, offset: 0 },
      { opacity: 0, offset: 0.25 },
      { opacity: 0, offset: 0.75 },
      { opacity: button.disabled ? 0.5 : 1, offset: 1 },
    ], { duration: 320 });
  }, [singlePane]);

  const switchLabel = expandedPane
    ? `${msgs.general.expandText} · ${expandedPane === "study" ? helpPane.label : studyPane.label}`
    : msgs.footer.swapSourceTarget;
  const swapButton = (
    <button ref={swapRef}
      type="button"
      onClick={() => {
        if (expandedPane) {
          changeExpandedPane(expandedPane === "study" ? "help" : "study");
        } else {
          rememberPassage();
          onSwapSides();
        }
      }}
      disabled={!srcLangReady}
      title={switchLabel}
      className={`${layout.flip} ${layout.underlineControl} absolute z-10 inline-grid size-8 cursor-pointer place-items-center bg-transparent text-index-blue focus-visible:outline-2 focus-visible:outline-offset-2 disabled:pointer-events-none disabled:opacity-50`}
      aria-label={switchLabel}
    >
      <span aria-hidden="true" className="text-[22px] leading-none">⇄</span>
    </button>
  );

  function paneButton(side: ReaderPane) {
    if (expandedPane === side) return null;
    const closed = expandedPane !== null;
    const { showStudy, hideStudy, showReference, hideReference } = msgs.general;
    const label = side === "study" ? (closed ? showStudy : hideStudy) : (closed ? showReference : hideReference);
    const pane = side === "study" ? studyPane : helpPane;
    const Icon = closed ? paneIcons[side].open : paneIcons[side].close;
    return (
      <button data-edge={side}
        type="button" title={label} aria-label={native ? `${label} · ${pane.label}` : label} aria-expanded={!closed}
        className={`${layout.paneButton} ${layout.underlineControl} absolute hidden size-8 cursor-pointer place-items-center text-muted-foreground md:grid`}
        onClick={() => changeExpandedPane(closed ? null : side === "study" ? "help" : "study")}>
        <Icon aria-hidden="true" className="size-[18px]" strokeWidth={1.5} />
        {native && <ChevronDown aria-hidden="true" className={`${app.edgeCaret} ${layout.disclosureChevron} ${pane.colors.text}`} size={18} strokeWidth={2.5} />}
      </button>
    );
  }

  function renderTag(side: ReaderPane) {
    const pane = side === "study" ? studyPane : helpPane;
    const tagClassName = `py-1 font-mono text-[13px] font-semibold uppercase leading-[1.4] tracking-[0.055em] ${pane.colors.text}`;
    const visible = mobileFocus === null || mobileFocus === side;
    const { showStudy, hideStudy, showReference, hideReference } = msgs.general;
    const action = side === "study" ? (visible ? hideStudy : showStudy) : (visible ? hideReference : showReference);
    return (
      <div className={layout.tagSlot} data-pane={side} inert={!fixedControls && expandedPane !== null && expandedPane !== side}>
        {srcLangReady ? (
          <span className={`hidden truncate md:inline ${tagClassName}`}>
            {pane.label}
          </span>
        ) : (
          <span aria-hidden="true" className="h-[30px] w-16 max-w-full" />
        )}
        {srcLangReady && (
          <button
            type="button"
            aria-expanded={visible}
            aria-label={`${action} · ${pane.label}`}
            title={action}
            onClick={() => toggleMobilePane(side)}
            className={`hidden min-w-0 cursor-pointer items-center gap-1 focus-visible:outline-2 focus-visible:outline-ring max-md:inline-flex pointer-events-auto ${side === "study" ? "flex-row-reverse" : ""} ${tagClassName}`}
          >
            <span className={native ? app.languageName : "truncate"}>{pane.label}</span>
            {native && <span aria-hidden="true" className={app.languageCode}>{pane.lang}</span>}
            <ChevronDown aria-hidden="true" className={`${layout.disclosureChevron} size-3.5 shrink-0`} />
          </button>
        )}
        {side === "help" && (fixedControls || canBlur) && (
          <ScopeControl
            mirrorOnMobile
            scopes={blurScopes}
            icon={blurHelp ? <Opacity className="size-4" /> : <ScanText className="size-4" />}
            enabled={blurHelp} disabled={!canBlur}
            toggleLabel={msgs.footer.blur} settingsLabel={msgs.footer.blurSettingsLabel}
            toggleTitle={msgs.footer.blurInstruction} heading={msgs.footer.blurHeading} scope={blurMode} labels={msgs.blurModeToggle}
            onToggle={() => onSourceBlurEnabledChange(!sourceBlurEnabled)}
            onScopeChange={onBlurModeChange}
          />
        )}
        {!noListening && side === listenSlot && (
          <ScopeControl
            scopes={blurScopes}
            icon={listenEnabled && audioLoading ? <LoaderCircle className="size-4 motion-safe:animate-spin" /> : <ListenIcon className="size-4" />}
            enabled={listenEnabled} disabled={!session || loading}
            toggleLabel={msgs.listen.toggle} toggleTitle={`${msgs.listen.instruction} · ${listenTarget.label}`} settingsLabel={msgs.listen.settings}
            heading={msgs.listen.heading} scope={listenScope} labels={msgs.blurModeToggle}
            onToggle={() => enableListen(!listenEnabled)} onScopeChange={changeListenScope}
          >
            <PlaybackRateSettings label={msgs.listen.speed} />
            {previewVoice.settings(listenTarget.lang, listenTarget.label)}
            {recordedVoice.settings(listenTarget.lang, listenTarget.label)}
          </ScopeControl>
        )}
      </div>
    );
  }

  const ListenIcon = listenEnabled ? Volume2 : VolumeOff;

  const pageNumber = pageCount > 0 ? pageIndex + 1 : 0;
  const pageLabel = msgs.general.page;
  const swipe = usePageSwipe({ pageNumber, pageCount, onPrevPage, onNextPage });

  const inlineNavigation = native && maximized && !pdf?.positioned;
  const appNavigation = (
    <AppPageTurns compact={inlineNavigation} key={pageNumber} pageNumber={pageNumber} pageCount={pageCount}
      onPrevPage={onPrevPage} onNextPage={onNextPage} onSelectPage={onSelectPage} />
  );

  const reader = (
    <div ref={readerRef} data-expanded={expandedPane ?? undefined} data-pdf-layout={pdf?.positioned || undefined} className={`${layout.readerFrame} h-full flex flex-col overflow-hidden`}>
      <TextSurface className={`${layout.titleFrame} flex-1 min-h-0 flex flex-col overflow-hidden`}>
        <div
          data-mobile-focus={mobileFocus ?? undefined}
          className={`${layout.reader} relative flex-1 min-h-0 flex flex-col overflow-hidden`}
        >
          {/* -------------------------
           * Source / Study Language Headers
           * ------------------------- */}
          <div className={`${native ? app.languages : ""} ${layout.row} ${layout.header} bg-background relative shrink-0 py-2 text-[16px] font-medium font-sans leading-none text-foreground/90`}>
            {paneButton("study")}
            {renderTag("study")}
            {swapButton}
            {renderTag("help")}
            {paneButton("help")}
          </div>

          <div aria-hidden="true" className={`${layout.row} ${layout.columnRules}`}>
            <span />
            <span />
          </div>

          {/* -------------------------
           * [Source] | [Target] ParagraphGrid
           * ------------------------- */}
          <div {...((native || mobileReader) && !pdf?.positioned && !loading && !interaction.popoverOpen ? swipe : {})}
            className="relative flex flex-col flex-1 min-w-0 min-h-0 overflow-hidden">
            <div className="min-h-0 flex-1">
              <PassageReveal key={`${pageIndex}|${tgtLang}`}
                loading={loading} checkingSaved={checkingSaved}
                pageLabel={msgs.general.loadingPage} loadingLabel={loadingStage && msgs.footer[loadingStage]}>
                {!loading && (
                  <ParagraphGrid
                    pageFooter={inlineNavigation && pageCount > 1 ? appNavigation : undefined}
                    hiddenRows={currentPage?.hiddenRows}
                    keyboardStudyWords={!!pdf || [srcLang, tgtLang].some(lang => supportsLanguage("keyboardStudy", lang))}
                    className="text-[length:var(--reader-type-size,1.25rem)] leading-[1.65]"
                    key={`${currentPage?.id}|${tgtLang}`}
                    session={session}
                    passageLanguages={{ study: studyPane.lang, reference: helpPane.lang }}
                    sourceText={currentPage?.srcText ?? ""}
                    hideHelp={blurHelp}
                    translation={translation}
                    translating={loadingStage === "translating"}
                    imageBase={guest?.imageBase}
                    documentId={documentId ?? 0}
                    pageBlocks={currentPage?.blocks ?? []}
                    documentImages={documentImages}
                    blurMode={blurMode}
                    blurredSource={interaction.blurredSource}
                    setBlurredSource={interaction.setBlurredSource}
                    previewBlur={!mobileReader && !expandedPane}
                    hover={interaction.hover}
                    sourceHighlightIndices={interaction.sourceHighlightIndices}
                    targetHighlightIndices={interaction.targetHighlightIndices}
                    sourceHighlightClassName={helpPane.colors.highlight}
                    targetHighlightClassName={studyPane.colors.highlight}
                    isSwapped={isSwapped}
                    onSourceHover={interaction.onSourceHover}
                    onTargetHover={interaction.onTargetHover}
                    onTargetWordClick={(index, word) => {
                      setDefinitionIndex(index);
                      interaction.onTargetWordClick(index, word);
                    }}
                    onCloseAnnotation={() => interaction.onPopoverOpenChange(false)}
                    annotation={interaction.popoverOpen && session && interaction.selectedIndex !== null && (
                      interaction.onExplain ? <DictionaryCard key={interaction.selectedIndex}
                        alignment={session.alignment} swapped={isSwapped} index={interaction.selectedIndex}
                        entries={studyEntries} retryDictionary={dictionary.retry} retryBookmark={interaction.retryBookmark} reading={studyPane.lang} reference={helpPane.lang}
                        readingFontClass={readerFonts[readerFont].className}
                        busy={interaction.explanationLoading} error={interaction.explanationError}
                        definition={interaction.defineData} usage={interaction.explainData}
                        saved={interaction.isBookmarked}
                        onBookmarkTarget={guest ? undefined : interaction.onBookmarkTarget}
                        onToggleBookmark={guest
                          ? () => guest.request({kind: "definition", index: interaction.selectedIndex!, swapped: isSwapped})
                          : interaction.onToggleBookmark}
                        onExplain={guest
                          ? () => guest.request({kind: "explain", index: interaction.selectedIndex!, swapped: isSwapped})
                          : interaction.onExplain}
                        guest={guest ? {
                          explainLabel: guestCopy[toUiLang(uiLang)].explain,
                          onListen: (text) => guest.request({kind: "pronunciation", text, language: studyPane.lang, swapped: isSwapped}),
                        } : undefined}
                        onClose={() => interaction.onPopoverOpenChange(false)}
                      /> : (
                        <InlineAnnotation key={interaction.selectedIndex} anchor={interaction.anchorEl}
                          readerFont={readerFont} loading={interaction.explanationLoading}
                          defineData={interaction.defineData} explainData={interaction.explainData}
                          tgtLang={studyPane.lang} referenceLang={helpPane.lang}
                          isBookmarked={interaction.isBookmarked}
                          onToggleBookmark={interaction.onToggleBookmark}
                          onOpenChange={interaction.onPopoverOpenChange}
                        />
                      )
                    )}
                    selectedIndex={interaction.selectedIndex}
                    selectedSourceIndices={interaction.selectedSourceIndices}
                    speakingReferenceParagraph={speakingLanguage === helpPane.lang ? spokenParagraph : null}
                    listenScope={!noListening && listenEnabled ? listenScope : null}
                    onListen={(text, observe, side, paragraph, tokens, wordIndex) => {
                      const language = side === "study" ? studyPane.lang : helpPane.lang;
                      if (previewEnabled && catalogBookId && currentPage && previewVoice.saved[language] !== undefined) {
                        setSpokenParagraph(paragraph);
                        const preview = { book: catalogBookId, page: currentPage.pageNumber, scope: listenScope, tokens, voice: previewVoice.saved[language] || undefined };
                        void play(text, language, observe, language, undefined, false, undefined, { preview });
                        return;
                      }
                      if (guest) {
                        guest.request({kind: "pronunciation", text, language, swapped: isSwapped});
                        return;
                      }
                      setSpokenParagraph(paragraph);
                      const recording = recordingOf(language, listenScope, tokens);
                      if (language === "ja" && wordIndex !== undefined) {
                        const original = (side === "study") === isSwapped;
                        const pane = original ? session?.alignment.src : session?.alignment.tgt;
                        const surface = pane?.words[wordIndex] ?? text;
                        const japaneseUrl = japaneseClip(pane?.japaneseClips, wordIndex, surface);
                        if (japaneseUrl) void play(surface, language, observe, language, undefined, true, undefined, { japaneseUrl, recording });
                        else void play(text, language, observe, language, undefined, false, undefined, { recording });
                      } else if (language === "ar" && wordIndex !== undefined) {
                        const entries = side === "study" ? studyEntries : sampleReferenceDictionary ?? referenceDictionary.entries;
                        const reading = entries?.words[wordIndex]?.pronunciation;
                        const original = (side === "study") === isSwapped;
                        const pane = original ? session?.alignment.src : session?.alignment.tgt;
                        void play(pane?.words[wordIndex] ?? text, language, observe, language, undefined, true, reading ?? undefined, { recording });
                      } else {
                        void play(text, language, observe, language, undefined, false, undefined, { recording });
                      }
                    }}
                    expandedPane={focusedPane}
                  />
                )}
              </PassageReveal>
            </div>

          </div>
          <div role="status" aria-atomic="true" className="pointer-events-none absolute bottom-3 right-3 z-20">
            {audioError && (
              <p className="rounded-lg border bg-popover px-3 py-2 text-sm text-popover-foreground shadow-sm">{audioError === "busy" ? msgs.listen.busy : msgs.listen.error}</p>
            )}
          </div>
        </div>

        {/* -------------------------
         * Footer
         * ------------------------- */}
        {native ? (
          !inlineNavigation && appNavigation
        ) : (
          <footer className={`${layout.footer} flex shrink-0 justify-center border-t py-1 text-sm md:py-2`}>
            <PageTurns pageNumber={pageNumber} pageCount={pageCount} pageLabel={pageLabel}
              prevLabel={msgs.helpPopover.pageNav.prevPage} nextLabel={msgs.helpPopover.pageNav.nextPage}
              onPrevPage={onPrevPage} onNextPage={onNextPage} onSelectPage={page => onSelectPage(page - 1)} shortcuts />
          </footer>
        )}
      </TextSurface>


    </div>
  );

  const cardIndex = interaction.selectedIndex ?? definitionIndex;
  const cardPlayer = { ...player };
  if (previewEnabled && catalogBookId && currentPage && session && cardIndex !== undefined
    && previewVoice.saved[studyPane.lang] !== undefined) {
    cardPlayer.play = (text, lang, observe, key, rate, headword, reading, options) => {
      if (headword && lang === studyPane.lang) {
        const selection = studySelection(session.alignment, isSwapped, cardIndex);
        const parts = headingParts(session.alignment, isSwapped, selection.ids);
        const ids = parts.map(part => part.id);
        const preview = {
          book: catalogBookId, page: currentPage.pageNumber, scope: "definition", ids,
          tokens: [ids[0], ids[ids.length - 1] + 1] as [number, number],
          voice: previewVoice.saved[lang] || undefined,
        };
        return play(text, lang, observe, key, rate, headword, reading, { ...options, preview });
      }
      return play(text, lang, observe, key, rate, headword, reading, options);
    };
  }

  if (recordedVoice.choice(studyPane.lang) !== undefined && session && cardIndex !== undefined) {
    const pane = isSwapped ? session.alignment.src : session.alignment.tgt;
    cardPlayer.play = (text, lang, observe, key, rate, headword, reading, options) => {
      const found = lang === studyPane.lang ? cardSelection(pane, cardIndex, text, headword) : undefined;
      const recording = found && recordingOf(studyPane.lang, found.scope, found.tokens);
      return play(text, lang, observe, key, rate, headword, reading, { ...options, recording });
    };
  }

  return (
    <DefinitionPlayback.Provider value={{ player: cardPlayer, wordIndex: cardIndex, japaneseClips: (isSwapped ? session?.alignment.src : session?.alignment.tgt)?.japaneseClips }}>
      {reader}
    </DefinitionPlayback.Provider>
  );
}
