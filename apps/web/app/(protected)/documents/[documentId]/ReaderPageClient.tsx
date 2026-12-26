"use client";

import { useAuth } from "@clerk/nextjs";
import { type CSSProperties, useState, useMemo, useCallback, useEffect, useLayoutEffect, useSyncExternalStore, useRef } from "react";
import { useBabelingApp } from "@/app/hooks/useBabelingApp";
import app from "../feature/components/Reader/AppReader.module.css";
import { ChevronLeft, List, TableOfContents, Star } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useSearchParams } from "next/navigation";

import { Toaster } from "@/components/ui/sonner";
import layout from "../feature/components/Reader/ReaderLayout.module.css";
import {
  ReaderTypeSettings, defaultTypeSize, minTypeSize, maxTypeSize, defaultPageWidth, minPageWidth, maxPageWidth,
} from "../feature/components/Reader/ReaderTypeSettings";
import { HelpPopover } from "../feature/components/HelpInfo/HelpPopover";
import { PdfContext } from "../feature/components/Reader/PdfLayout";
import { PdfSettings,useSavedPdf } from "../feature/components/Reader/SavedPdf";
import { ReaderShell } from "../feature/components/ReaderShell";
import type { ReaderPane } from "../feature/components/Reader/ParagraphGrid";
import { readingSequence } from "../feature/lib/readingView";
import { TOCSheet } from "../feature/components/Navigation/TOCSheet";

import { BlurMode } from "../feature/types/blur";

import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { useReaderPageStyle } from "../feature/hooks/useReaderPageStyle";
import { useDocumentLoader } from "../feature/hooks/useDocumentLoader";
import { usePageSession } from "../feature/hooks/usePageSession";
import { saveStudyDirection } from "../feature/api/documents";
import { useProgressSync } from "../feature/hooks/useProgressSync";
import { recoveryCopy } from "@/app/i18n/recovery";
import {
  getCurrentDisplaySection,
  getSectionParent,
} from "../feature/lib/sections";
import { useMessages } from "@/app/hooks/useMessages";
import { pageNavigation } from "../feature/lib/pageNavigation";
import { readsOriginalByDefault, readerTargetLanguage } from "@/lib/langs";
import { contentCode } from "@/types/langs";
import { getLangLabel, toUiLang } from "@/app/i18n/messages";
import { useReaderInteraction } from "../feature/hooks/useReaderInteraction";

import type { LoadedDocument } from "../feature/types/document";
import type { ReaderSession } from "../feature/types/readerSession";
import type { UiUpdate } from "../feature/lib/pageSession";

export type PublishedReader = {
  document: LoadedDocument;
  session: ReaderSession | null;
  reference: string;
  setPage: (page: number) => void;
  updateUi: (update: UiUpdate) => void;
};
type DirectionChoice = { override: boolean | null };

const typeSizeKey = "babeling.readerTypeSize";
const pageWidthKey = "babeling.readerPageWidth";

function readLayoutSetting(key: string, min: number, max: number, fallback: number) {
  const stored = window.localStorage.getItem(key);
  const value = stored === null ? fallback : Number(stored);
  return Number.isInteger(value) && value >= min && value <= max ? value : fallback;
}

const phoneQuery = "(width < 48rem)";
function subscribeToViewport(update: () => void) {
  const query = window.matchMedia(phoneQuery);
  query.addEventListener("change", update);
  return () => query.removeEventListener("change", update);
}

export default function ReaderPageClient({
  documentId, published,
}: {
  documentId: string; published?: PublishedReader;
}) {
  // -------------------------
  // Setup router / use UI language messages
  // -------------------------
  const native = useBabelingApp();
  const { isSignedIn } = useAuth();
  const searchParams = useSearchParams();
  const m = useMessages();
  const { pageStyle, preference: pageStylePreference, choosePageStyle } = useReaderPageStyle();
  const [{ typeSize, pageWidth }, setReaderLayout] = useState({ typeSize: defaultTypeSize, pageWidth: defaultPageWidth });
  useEffect(() => {
    try {
      const typeSize = readLayoutSetting(typeSizeKey, minTypeSize, maxTypeSize, defaultTypeSize);
      const pageWidth = readLayoutSetting(pageWidthKey, minPageWidth, maxPageWidth, defaultPageWidth);
      // Browser storage is first available after hydration.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setReaderLayout({ typeSize, pageWidth });
    } catch { /* The reader also works without browser storage. */ }
  }, []);

  function changeTypeSize(next: number) {
    setReaderLayout(previous => ({ ...previous, typeSize: next }));
    if (!isSignedIn) return;
    try {
      window.localStorage.setItem(typeSizeKey, String(next));
    } catch { /* Keep the selection for this session. */ }
  }


  const {
    srcLang: prefSrcLang,
    tgtLang: prefTgtLang,
    uiLang: prefUiLang,
    loading: prefsLoading,
  } = useUserPreferences();

  // -------------------------
  // Normalize / default search params (documentId, tgtLang, pageIndex)
  // -------------------------
  const docId = useMemo(() => {
    const n = Number(documentId);
    return Number.isFinite(n) ? n : null;
  }, [documentId]);

  const requestedPageNumber = Number(searchParams.get("page") ?? 1);
  
  const requestedPage = Number.isFinite(requestedPageNumber)
    ? Math.max(1, Math.min(Math.floor(requestedPageNumber), Number.MAX_SAFE_INTEGER))
    : 1;
  const { document: savedDocument, userId, loadNextPage, error: documentError, retry: retryDocument } = useDocumentLoader(published ? null : docId, requestedPage);
  const document = published?.document ?? savedDocument;
  const tgtLang = published?.reference ?? readerTargetLanguage(
    document, searchParams.get("tgt") ?? undefined,
    prefSrcLang, prefTgtLang, prefsLoading,
  );
  const documentTitle = document ? document.title ?? m.reader.toc.untitledDocument : undefined;
  const sequence = useMemo(() => readingSequence(document?.totalPages ?? 0, document?.readingView),
    [document?.totalPages, document?.readingView]);
  const pageCount = sequence.count;
  const physical = published?.document.pages[0]?.pageNumber ?? requestedPage;
  const pageIndex = sequence.indexOf(physical);
  const resolved = sequence.pages[pageIndex];
  const currentPage = document?.pages.find(page => page.pageNumber === resolved) ?? null;
  const sections = useMemo(() => sequence.contents(document?.sections ?? []), [sequence, document?.sections]);
  const pdf = useSavedPdf(document?.documentId,currentPage);
  const [pdfFixed,setPdfFixed]=useState(true);
  const [pdfZoom,setPdfZoom]=useState(100);
  const [trimPdfMargins, setTrimPdfMargins] = useState(true);
  const canPositionPdf=!!pdf.layout && (!!pdf.layout.background || !currentPage?.srcText);


  const chapterTitle = useMemo(() => {
    if (!document) return null;
    const section = getCurrentDisplaySection(pageIndex + 1, sections);
    if (!section) return null;
    const heading = section.title?.trim()
      || getSectionParent(section, sections)?.title?.trim()
      || null;
    return heading === document.title?.trim() ? null : heading;
  }, [document, pageIndex, sections]);

  // -------------------------
  // Begin ReaderSession for the current document / pageIndex / tgtLang
  // -------------------------
  const {
    session: savedSession,
    nextAlignment,
    translation,
    stage,
    failed,
    retry,
    updateCachedUi: updateSavedUi,
  } = usePageSession(published ? null : currentPage, document?.srcLang, tgtLang, loadNextPage, document?.catalogBookId, userId);
  const session = published ? published.session : savedSession;
  const updateCachedUi = published?.updateUi ?? updateSavedUi;
  const passageLoadingStage = !failed && !session && (stage === "translating" || stage === "aligning")
    ? stage : null;

  // -------------------------
  // Reader UI toggles
  // -------------------------
  const [blurMode, setBlurMode] = useState<BlurMode>("sentence");
  const [sourceBlurEnabled, setSourceBlurEnabled] = useState(false);
  const [expandedPane, setExpandedPane] = useState<ReaderPane | null>(null);
  const uiLang = toUiLang(prefUiLang);
  const { rtl, prevKey, nextKey } = pageNavigation(uiLang);
  // isSwapped tells alignment and annotations to use the original as study text.
  const studyOriginalByDefault = readsOriginalByDefault(document?.srcLang, tgtLang, {
    srcLang: prefSrcLang, tgtLang: prefTgtLang, uiLang,
  });
  const [directionOverride, setDirectionOverride] = useState<boolean | null | undefined>();
  const savedDirection = directionOverride === undefined ? (document?.studyDirections?.[tgtLang] ?? document?.studyOriginal) : directionOverride;
  const isSwapped = savedDirection ?? studyOriginalByDefault;
  const tabTitle = documentTitle?.trim() || (document ? m.reader.toc.untitledDocument : m.nav.reader);
  const readerSource = document?.srcLang ?? prefSrcLang ?? "en";
  const languagePair = document?.srcLang && tgtLang
    ? (isSwapped ? [document.srcLang, tgtLang] : [tgtLang, document.srcLang]).join(" / ").toUpperCase()
    : "";
  const browserTitle = languagePair ? `${tabTitle} · ${languagePair}` : tabTitle;
  const pendingDirection = useRef<DirectionChoice | null>(null);
  const [directionSaveFailed, setDirectionSaveFailed] = useState(false);
  const [maximized, setMaximized] = useState(false);
  const maximizeLabel = maximized ? m.reader.general.restoreReader : m.reader.general.maximizeReader;

  // -------------------------
  // Wire blurredSource to session.ui via updateCachedUi
  // -------------------------
  const blurredSource = session?.ui.blurredSource ?? new Set<number>();

  const setBlurredSource = useCallback(
    (u: Set<number> | ((prev: Set<number>) => Set<number>)) => {
      updateCachedUi((prevUi) => {
        const next =
          typeof u === "function" ? u(prevUi.blurredSource) : u;

        return { ...prevUi, blurredSource: next };
      })
    },
    [updateCachedUi]
  );

  // -------------------------
  // Interaction hook
  // -------------------------
  const interaction = useReaderInteraction({
    session,
    isSwapped,
    documentId: document?.documentId ?? null,
    pageId: currentPage?.id ?? null,
    srcLang: document?.srcLang ?? "en",
    tgtLang,
    sourceBlurEnabled,
    blurredSource,
    setBlurredSource,
    updateCachedUi,
  });

  async function swapStudyLanguage() {
    if (!document || prefsLoading) return;
    const pending = pendingDirection.current;
    const next = !(pending ? pending.override ?? studyOriginalByDefault : isSwapped);
    const override = next;
    interaction.onPopoverOpenChange(false);
    setDirectionSaveFailed(false);
    setDirectionOverride(override);
    if (published) return;
    pendingDirection.current = { override };
    if (pending) return;

    // Keep one save in flight. Clicks during that save replace the queued choice.
    let confirmed = savedDirection ?? null;
    while (pendingDirection.current) {
      const choice: DirectionChoice = pendingDirection.current;
      try {
        await saveStudyDirection(document.documentId, choice.override, tgtLang);
        confirmed = choice.override;
        if (pendingDirection.current.override === confirmed) break;
      } catch {
        if (pendingDirection.current !== choice) continue;
        setDirectionOverride(confirmed);
        setDirectionSaveFailed(true);
        break;
      }
    }
    pendingDirection.current = null;
  }

  // -------------------------
  // Page navigation => update URL
  // -------------------------

  const blurSyncKeyRef = useRef<string | null>(null);
  const [contentsOpen, setContentsOpen] = useState(false);
  const phone = useSyncExternalStore(subscribeToViewport, () => window.matchMedia(phoneQuery).matches, () => false);
  const drawerOpen = contentsOpen && (phone || native);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const spreadRef = useRef<HTMLDivElement>(null);
  const anchorRef = useRef<{ row: HTMLElement; offset: number; watchResize: boolean } | null>(null);

  function rememberPassage(watchResize: boolean) {
    const scroll = spreadRef.current?.querySelector<HTMLElement>("[data-reader-scroll]");
    if (phone || !scroll || scroll.scrollTop <= 0) return;
    const top = scroll.getBoundingClientRect().top;
    const row = Array.from(scroll.querySelectorAll<HTMLElement>("[data-reading-row]")).find(r => r.getBoundingClientRect().bottom > top);
    anchorRef.current = row ? { row, offset: row.getBoundingClientRect().top - top, watchResize } : null;
  }

  function toggleContents(next: boolean) {
    rememberPassage(true);
    setContentsOpen(next);
  }

  function changePageWidth(next: number) {
    if (next === pageWidth) return;
    rememberPassage(false);
    setReaderLayout(previous => ({ ...previous, pageWidth: next }));
    if (!isSignedIn) return;
    try {
      window.localStorage.setItem(pageWidthKey, String(next));
    } catch { /* Keep the selection for this session. */ }
  }

  useLayoutEffect(() => {
    const anchor = anchorRef.current;
    anchorRef.current = null;
    const scroll = spreadRef.current?.querySelector<HTMLElement>("[data-reader-scroll]");
    if (!anchor || !scroll) return;
    const { row, offset, watchResize } = anchor;
    const restore = () => {
      if (!row.isConnected) return;
      const bounds = row.getBoundingClientRect();
      scroll.scrollTop += bounds.top - scroll.getBoundingClientRect().top - Math.max(offset, 1 - bounds.height);
    };
    restore();
    if (!watchResize) return;
    // Contents continues rewrapping paragraphs until the rail finishes sliding.
    const observer = new ResizeObserver(restore);
    observer.observe(scroll);
    const timer = window.setTimeout(() => observer.disconnect(), 350);
    return () => { observer.disconnect(); window.clearTimeout(timer); };
  }, [contentsOpen, pageIndex, pageWidth]);

  const restoreTrigger = useRef(false);
  function closeContents() {
    restoreTrigger.current = true;
    toggleContents(false);
  }
  useLayoutEffect(() => {
    if (!contentsOpen && restoreTrigger.current) {
      restoreTrigger.current = false;
      triggerRef.current?.focus({ preventScroll: true });
    }
  }, [contentsOpen]);
  useLayoutEffect(() => {
    if (!session || !currentPage?.id) {
      blurSyncKeyRef.current = null;
      return;
    }

    const nextKey = `${currentPage.id}|${tgtLang}|${isSwapped ? "swapped" : "default"}`;
    if (blurSyncKeyRef.current === nextKey) return;

    const sourceWordCount = isSwapped
      ? session.alignment.tgt.words.length
      : session.alignment.src.words.length;

    updateCachedUi((prevUi) => ({
      ...prevUi,
      blurredSource: new Set(Array.from({ length: sourceWordCount }, (_, i) => i)),
      navSentId: -1,
      navParId: -1,
    }));
    blurSyncKeyRef.current = nextKey;
  }, [session, currentPage?.id, tgtLang, isSwapped, updateCachedUi]);

  const setPhysicalPage = useCallback(
    (nextIndex: number) => {
      if (published) { published.setPage(nextIndex + 1); return; }
      const sp = new URLSearchParams();
      sp.set("page", String(nextIndex + 1));
      sp.set("tgt", tgtLang);
      // The document is already open. Let the local cache supply the new passage.
      window.history.replaceState(null, "", `?${sp.toString()}`);
    },
    [tgtLang, published]
  );

  const setPage = useCallback((index: number) => {
    const number = sequence.pages[index];
    if (number) setPhysicalPage(number - 1);
  }, [sequence, setPhysicalPage]);

  useEffect(() => {
    if (resolved && resolved !== physical) setPhysicalPage(resolved - 1);
  }, [physical, resolved, setPhysicalPage]);

  const onPrevPage = useCallback(() => {
    setPage(Math.max(0, pageIndex - 1));
  }, [setPage, pageIndex]);

  const onNextPage = useCallback(() => {
    setPage(Math.min(pageCount - 1, pageIndex + 1));
  }, [setPage, pageCount, pageIndex]);

  // -------------------------
  // Source reveal navigation (arrow keys)
  // -------------------------
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof Element && e.target.closest('[role="dialog"], .cl-modalContent')) return;
      if (contentsOpen && e.target instanceof Element && e.target.closest("#reader-contents")) return;
      if (e.target instanceof Element && e.target.closest("[data-reader-shortcuts]")) return;
      if (interaction.popoverOpen) return;
      if (e.target instanceof HTMLInputElement || (e.target instanceof Element && e.target.closest('[role="slider"]'))) return;

      const isArrow = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key);
      if (!isArrow) return;

      if (expandedPane && !e.ctrlKey && !e.metaKey) return;
      e.preventDefault();

      if (e.ctrlKey || e.metaKey) {
        if (e.key === prevKey) onPrevPage();
        if (e.key === nextKey) onNextPage();
        return;
      }

      if (e.key === prevKey) interaction.revealPrev("sentence");
      if (e.key === nextKey) interaction.revealNext("sentence");
      if (e.key === "ArrowUp") interaction.revealPrev("paragraph");
      if (e.key === "ArrowDown") interaction.revealNext("paragraph");
    };

    window.addEventListener("keydown", onKeyDown, true);
    return () => window.removeEventListener("keydown", onKeyDown, true);
  }, [contentsOpen, expandedPane, interaction, onPrevPage, onNextPage, prevKey, nextKey]);

  // -------------------------
  // Save progress in visit order, including a quick exit after a page turn.
  // -------------------------
  const recovery = recoveryCopy(prefUiLang);
  const progress = useProgressSync(userId, published ? undefined : document?.documentId, tgtLang,
    currentPage && pageCount > 0 ? currentPage.pageNumber : undefined);

  const backButton = native && (
    <button data-feedback type="button" className={app.back} inert={drawerOpen} aria-label={m.library.back}
      onClick={() => window.dispatchEvent(new Event("babeling:back"))}>
      <ChevronLeft aria-hidden="true" />
    </button>
  );
  if (!published && (isSignedIn === false || documentError === "auth")) return (
    <div role="alert" className="flex items-center gap-3 p-4 text-sm">
      {backButton}
      {m.browse.signInRequired}
      <button className="underline" onClick={() => window.location.reload()}>{m.nav.signIn}</button>
      <a className="underline" href="/browse">{m.nav.browse}</a>
    </div>
  );
  if (documentError) return (
    <div inert={drawerOpen} role="alert" className="flex items-center gap-3 p-4 text-sm">
      <title>{browserTitle}</title>
      {backButton}
      {documentError === "missing" ? recovery.missing : recovery.book}
      {documentError !== "missing" && <button type="button" onClick={retryDocument} className="underline">{recovery.retry}</button>}
      <a href="/library" className="underline">{m.nav.library}</a>
    </div>
  );

  return (
    <div data-page-style={pageStyle} data-reader-maximized={maximized || undefined} className="h-full min-h-0 overflow-hidden">
      <title>{browserTitle}</title>
      <div
        onKeyDown={e => { if (contentsOpen && e.key === "Escape" && !e.defaultPrevented && !interaction.popoverOpen) closeContents(); }}
        data-contents-open={contentsOpen || undefined}
        className={`${layout.contentsLayout} relative grid h-full min-h-0 grid-rows-[minmax(0,1fr)] overflow-hidden`}
      >
        <TOCSheet
          open={contentsOpen}
          sections={sections}
          bookId={document?.readingView ? document.catalogBookId : null}
          uiLang={uiLang}
          documentTitle={documentTitle}
          documentAuthor={document?.author}
          originalLanguage={document?.originalLang ? {
            code: document.originalLang,
            label: m.browse.originalLanguage.replace("{language}", getLangLabel(document.originalLang, m.langs)),
          } : undefined}
          onClose={closeContents}
          coverImageSrc={document?.coverImageSrc ?? null}
          msgs={m.reader}
          currentPageNumber={pageIndex + 1}
          onSelectSection={(section) => { if (phone || native) closeContents(); setPage(section.firstPageNumber - 1); }}
        />
        {drawerOpen && (
          <button
            type="button"
            tabIndex={-1}
            aria-label={m.reader.toc.closeContents}
            className={layout.contentsBackdrop}
            onClick={closeContents}
          />
        )}
        <div ref={spreadRef} onClick={contentsOpen && !drawerOpen ? event => {
          if (event.target instanceof Node && !triggerRef.current?.contains(event.target)) toggleContents(false);
        } : undefined} style={{
          "--reader-type-size": `${typeSize / 16}rem`,
          "--reader-width-step": pageWidth,
        } as CSSProperties} className="isolate col-start-2 flex min-h-0 min-w-0 flex-col overflow-hidden bg-background text-foreground">
          <div className={`${layout.titleFrame} ${native ? app.topBar : ""} mx-auto w-full max-w-[90rem] shrink-0`}>
            <div className={`${layout.titleBar} ${native ? app.toolbar : ""} flex h-12 items-center gap-2`}>
              {backButton}
              {native ? (
                <button data-feedback type="button" ref={triggerRef} className={app.title} aria-expanded={contentsOpen}
                  aria-controls="reader-contents" title={m.reader.toc.contents} aria-label={maximized ? m.reader.toc.contents : undefined}
                  onClick={() => contentsOpen ? closeContents() : toggleContents(true)}>
                  <TableOfContents aria-hidden="true" size={20} />
                  <span>
                    <span className="sr-only">{m.reader.toc.contents} </span>
                    <span className="block truncate font-serif text-lg font-semibold">{documentTitle || m.reader.toc.contents}</span>
                    {chapterTitle && chapterTitle !== documentTitle && (
                      <span className="block truncate text-xs text-muted-foreground">{chapterTitle}</span>
                    )}
                  </span>
                </button>
              ) : (
                <>
                  <Button ref={triggerRef} variant="ghost" size="icon-sm" title={contentsOpen ? m.reader.toc.closeContents : m.reader.toc.contents}
                    aria-label={contentsOpen ? m.reader.toc.closeContents : m.reader.toc.contents} aria-controls="reader-contents" aria-expanded={contentsOpen}
                    onClick={() => contentsOpen ? closeContents() : toggleContents(true)}
                    className={`${layout.contentsTrigger} ${layout.underlineControl} relative cursor-pointer text-index-blue hover:bg-transparent hover:text-index-blue dark:hover:bg-transparent`}>
                    <List className="size-4" aria-hidden="true" />
                  </Button>
                  <div className="flex min-w-0 flex-1 items-baseline gap-2">
                    {documentTitle !== undefined && (
                      <span className={`min-w-0 truncate font-serif text-xl italic ${chapterTitle ? "max-md:hidden" : ""}`} dir="auto" title={documentTitle}>
                        {documentTitle}
                      </span>
                    )}
                    {chapterTitle && (
                      <>
                        <span aria-hidden="true" className="hidden text-muted-foreground md:inline">·</span>
                        <span className="min-w-0 truncate font-sans text-sm text-muted-foreground" dir="auto" title={chapterTitle}>
                          {chapterTitle}
                        </span>
                      </>
                    )}
                  </div>
                </>
              )}
              <HelpPopover pageStyle={pageStyle} inert={drawerOpen}
                mobile={phone || native ? {
                  swipe: pageCount > 1 && !(pdfFixed && canPositionPdf),
                  reading: contentCode(isSwapped ? readerSource : tgtLang),
                  reference: contentCode(isSwapped ? tgtLang : readerSource),
                } : undefined}
              />
              <ReaderTypeSettings pageStyle={pageStyle} pageStylePreference={pageStylePreference} onPageStyleChange={choosePageStyle}
                size={typeSize} onSizeChange={changeTypeSize} pageWidth={phone ? undefined : { value: pageWidth, onChange: changePageWidth }}
                inert={drawerOpen} />
              {document?.sourceKind === "pdf" && <PdfSettings fixed={pdfFixed} zoom={pdfZoom} onFixed={setPdfFixed}
                onZoom={setPdfZoom} trimMargins={trimPdfMargins} onTrimMargins={setTrimPdfMargins} inert={drawerOpen} pageStyle={pageStyle} available={canPositionPdf}/>}
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className={`${layout.underlineControl} ${native ? app.focusButton : ""} relative size-11 cursor-pointer justify-self-end text-index-blue hover:bg-transparent hover:text-index-blue dark:hover:bg-transparent`}
                inert={drawerOpen}
                data-feedback={native || undefined}
                aria-label={maximizeLabel}
                title={maximizeLabel}
                onClick={() => setMaximized(value => !value)}
              >
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="var(--index-blue, #2148ac)"
                  strokeWidth="2"
                  aria-hidden="true"
                  className="size-4"
                >
                  <path d={maximized
                    ? "M3 8h5V3 M16 3v5h5 M21 16h-5v5 M8 21v-5H3"
                    : "M3 8V3h5 M16 3h5v5 M21 16v5h-5 M8 21H3v-5"}
                  />
                </svg>
              </Button>
            </div>
          </div>

          {progress.unsynced && <div role="status" className="px-4 py-1 text-center text-sm">
            {recovery.progress} <button className="underline" onClick={progress.save}>{recovery.retry}</button>
          </div>}
          {directionSaveFailed && (
            <p role="alert" className="px-4 text-center text-sm text-destructive">
              {m.reader.footer.swapSaveError}
            </p>
          )}

          {failed && (
            <div inert={drawerOpen} role="alert" className="flex items-center justify-center gap-3 px-4 py-1 text-sm">
              {stage === "loading" ? recovery.book : stage === "saving" ? m.reader.footer.saveFailed : stage === "aligning"
                ? m.reader.footer.alignFailed : m.reader.footer.translationFailed}
              <button type="button" onClick={retry} className="underline">{m.reader.footer.retry}</button>
            </div>
          )}

          <div inert={drawerOpen} className="min-h-0 flex-1 overflow-hidden">
            <div className={`mx-auto h-full w-full overflow-hidden ${pdfFixed && canPositionPdf ? "max-w-[110rem]" : "max-w-[90rem]"}`}>
              {pdf.error && <p role="status">{recovery.pdf} <button className="underline" onClick={pdf.retry}>{recovery.retry}</button></p>}
              <PdfContext.Provider value={pdf.layout?{layout:pdf.layout,positioned:pdfFixed && canPositionPdf,zoom:pdfZoom,trimMargins:trimPdfMargins}:null}>
              <ReaderShell key={document?.documentId}
                srcLang={readerSource}
                srcLangReady={document != null && !!tgtLang && !prefsLoading}
                tgtLang={tgtLang}
                langLabels={m.langs}
                isSwapped={isSwapped}
                maximized={maximized}
                expandedPane={expandedPane}
                setExpandedPane={setExpandedPane}
                onSwapSides={swapStudyLanguage}
                documentId={document?.documentId ?? null}
                catalogBookId={document?.catalogBookId}
                currentPage={pdf.page}
                documentImages={document?.images ?? []}
                session={session}
                nextAlignment={nextAlignment}
                translation={translation}
                loading={prefsLoading || !currentPage || pdf.pending}
                checkingSaved={!published && !failed && !session && !translation && (stage === "loading" || stage === "idle" || stage === "refreshing")}
                loadingStage={passageLoadingStage}
                pageIndex={pageIndex}
                pageCount={pageCount}
                onSelectPage={setPage}
                onPrevPage={onPrevPage}
                onNextPage={onNextPage}
                blurMode={blurMode}
                onBlurModeChange={setBlurMode}
                sourceBlurEnabled={sourceBlurEnabled}
                onSourceBlurEnabledChange={setSourceBlurEnabled}
                interaction={{
                  blurredSource,
                  setBlurredSource,
                  ...interaction,
                }}
                msgs={m.reader}
              />
              </PdfContext.Provider>
            </div>
          </div>

        </div>
      </div>

      <Toaster
        position={rtl ? "bottom-left" : "bottom-right"}
        duration={2500}
        visibleToasts={1}
        icons={{ success: <Star aria-hidden className="size-4 fill-amber-400 text-amber-600" /> }}
        style={{ width: "min(22rem, calc(100vw - 2rem))", insetInlineStart: "auto", insetInlineEnd: "1rem" }}
        toastOptions={{
          className: "font-sans",
          style: {
            width: "max-content", maxWidth: "100%", insetInlineStart: "auto", insetInlineEnd: 0,
            padding: "0.625rem 0.875rem", gap: "0.625rem", borderRadius: 0,
            borderColor: "var(--border-strong)",
            boxShadow: `inset ${rtl ? -3 : 3}px 0 var(--index-blue), 0 2px 8px rgb(0 0 0 / 0.08)`,
          },
        }}
      />
    </div>
  );
}
