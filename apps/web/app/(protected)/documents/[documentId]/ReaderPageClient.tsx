"use client";

import { type CSSProperties, useState, useMemo, useCallback, useEffect, useLayoutEffect, useSyncExternalStore, useRef } from "react";
import { List } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useSearchParams } from "next/navigation";

import { Toaster } from "@/components/ui/sonner";
import layout from "../feature/components/Reader/ReaderLayout.module.css";
import {
  ReaderTypeSettings, defaultTypeSize, minTypeSize, maxTypeSize, defaultPageWidth, minPageWidth, maxPageWidth,
} from "../feature/components/Reader/ReaderTypeSettings";
import { HelpPopover } from "../feature/components/HelpInfo/HelpPopover";
import { ReaderShell } from "../feature/components/ReaderShell";
import type { ReaderPane } from "../feature/components/Reader/ParagraphGrid";
import { TOCSheet } from "../feature/components/Navigation/TOCSheet";

import { BlurMode } from "../feature/types/blur";

import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { useReaderPageStyle } from "../feature/hooks/useReaderPageStyle";
import { useDocumentLoader } from "../feature/hooks/useDocumentLoader";
import { usePageSession } from "../feature/hooks/usePageSession";
import { saveStudyDirection } from "../feature/api/documents";
import { saveReadProgress } from "../feature/api/readProgress";
import {
  getCurrentDisplaySection,
  getSectionParent,
} from "../feature/lib/sections";
import { useMessages } from "@/app/hooks/useMessages";
import { readsOriginalByDefault, readerTargetLanguage } from "@/lib/langs";
import { getLangLabel, toUiLang } from "@/app/i18n/messages";
import { useReaderInteraction } from "../feature/hooks/useReaderInteraction";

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
  documentId,
}: {
  documentId: string;
}) {
  // -------------------------
  // Setup router / use UI language messages
  // -------------------------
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
  const { document, userId, loadNextPage, error: documentError, retry: retryDocument } = useDocumentLoader(docId, requestedPage);
  const tgtLang = readerTargetLanguage(
    document, searchParams.get("tgt") ?? undefined,
    prefSrcLang, prefTgtLang, prefsLoading,
  );
  const documentTitle = document ? document.title ?? m.reader.toc.untitledDocument : undefined;
  const pageCount = document?.totalPages ?? 0;
  const pageIndex = Math.max(0, Math.min(requestedPage, pageCount) - 1);
  const currentPage = document?.pages.find(page => page.pageNumber === pageIndex + 1) ?? null;

  const chapterTitle = useMemo(() => {
    if (!document) return null;
    const section = getCurrentDisplaySection(pageIndex + 1, document.sections);
    if (!section) return null;
    return section.title?.trim()
      || getSectionParent(section, document.sections)?.title?.trim()
      || null;
  }, [document, pageIndex]);

  // -------------------------
  // Begin ReaderSession for the current document / pageIndex / tgtLang
  // -------------------------
  const {
    session,
    translation,
    stage,
    failed,
    retry,
    updateCachedUi,
  } = usePageSession(currentPage, document?.srcLang, tgtLang, loadNextPage, document?.catalogBookId, userId);
  const passageLoadingStage = !failed && !session && (stage === "translating" || stage === "aligning")
    ? stage : null;

  // -------------------------
  // Reader UI toggles
  // -------------------------
  const [blurMode, setBlurMode] = useState<BlurMode>("sentence");
  const [sourceBlurEnabled, setSourceBlurEnabled] = useState(false);
  const [expandedPane, setExpandedPane] = useState<ReaderPane | null>(null);
  const uiLang = toUiLang(prefUiLang);
  // isSwapped tells alignment and annotations to use the original as study text.
  // If neither language matches the interface, study the requested translation.
  const studyOriginalByDefault = readsOriginalByDefault(document?.srcLang, tgtLang, uiLang);
  const [directionOverride, setDirectionOverride] = useState<boolean | null | undefined>();
  const savedDirection = directionOverride === undefined ? (document?.studyDirections?.[tgtLang] ?? document?.studyOriginal) : directionOverride;
  const isSwapped = savedDirection ?? studyOriginalByDefault;
  const tabTitle = documentTitle?.trim() || (document ? m.reader.toc.untitledDocument : m.nav.reader);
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

  const setPage = useCallback(
    (nextIndex: number) => {
      const sp = new URLSearchParams();
      sp.set("page", String(nextIndex + 1));
      sp.set("tgt", tgtLang);
      // The document is already open. Let the local cache supply the new passage.
      window.history.replaceState(null, "", `?${sp.toString()}`);
    },
    [tgtLang]
  );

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
      if (contentsOpen && e.target instanceof Element && e.target.closest("#reader-contents")) return;
      if (e.target instanceof Element && e.target.closest("[data-reader-shortcuts]")) return;
      if (interaction.popoverOpen) return;
      if (e.target instanceof HTMLInputElement) return;

      const isArrow = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key);
      if (!isArrow) return;

      if (expandedPane && !e.ctrlKey && !e.metaKey) return;
      e.preventDefault();

      if (e.ctrlKey || e.metaKey) {
        if (e.key === "ArrowLeft") onPrevPage();
        if (e.key === "ArrowRight") onNextPage();
        return;
      }

      if (e.key === "ArrowLeft") interaction.revealPrev("sentence");
      if (e.key === "ArrowRight") interaction.revealNext("sentence");
      if (e.key === "ArrowUp") interaction.revealPrev("paragraph");
      if (e.key === "ArrowDown") interaction.revealNext("paragraph");
    };

    window.addEventListener("keydown", onKeyDown, true);
    return () => window.removeEventListener("keydown", onKeyDown, true);
  }, [contentsOpen, expandedPane, interaction, onPrevPage, onNextPage]);

  // -------------------------
  // Save progress in visit order, including a quick exit after a page turn.
  // -------------------------
  const progressQueue = useRef(Promise.resolve());
  useEffect(() => {
    if (!document?.documentId) return;
    if (!tgtLang) return;
    if (!currentPage || pageCount <= 0) return;

    const currentPageNumber = pageIndex + 1;  // DB pages are 1-indexed

    progressQueue.current = progressQueue.current.then(async () => {
      await saveReadProgress({ documentId: document.documentId, tgtLang, currentPageNumber });
    }).catch(err => console.error("Failed to save read progress", err));
  }, [document?.documentId, pageIndex, pageCount, tgtLang, currentPage]);


  // -------------------------
  // basic error handling for now
  // -------------------------
  if (documentError) return (
    <div inert={phone && contentsOpen} role="alert" className="flex items-center gap-3 p-4 text-sm">
      <title>{browserTitle}</title>
      {documentError}
      <button type="button" onClick={retryDocument} className="underline">{m.reader.footer.retry}</button>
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
          sections={document?.sections ?? []}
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
          onSelectSection={(section) => { if (phone) closeContents(); setPage(section.firstPageNumber - 1); }}
        />
        <div ref={spreadRef} style={{
          "--reader-type-size": `${typeSize / 16}rem`,
          "--reader-width-step": pageWidth,
        } as CSSProperties} className="isolate col-start-2 flex min-h-0 min-w-0 flex-col overflow-hidden bg-background text-foreground">
          <div className={`${layout.titleFrame} mx-auto w-full max-w-[90rem] shrink-0`}>
            <div className={`${layout.titleBar} flex h-12 items-center gap-2`}>
              <Button ref={triggerRef} variant="ghost" size="icon-sm" title={contentsOpen ? m.reader.toc.closeContents : m.reader.toc.contents}
                aria-label={contentsOpen ? m.reader.toc.closeContents : m.reader.toc.contents} aria-controls="reader-contents" aria-expanded={contentsOpen}
                onClick={() => contentsOpen ? closeContents() : toggleContents(true)}
                className={`${layout.contentsTrigger} ${layout.underlineControl} relative cursor-pointer text-index-blue hover:bg-transparent hover:text-index-blue dark:hover:bg-transparent`}>
                <List className="size-4" aria-hidden="true" />
              </Button>
              <div className="flex min-w-0 flex-1 items-baseline gap-2">
                {documentTitle !== undefined && (
                  <span className={`min-w-0 truncate font-reading text-xl italic ${chapterTitle ? "max-md:hidden" : ""}`} title={documentTitle}>
                    {documentTitle}
                  </span>
                )}
                {chapterTitle && (
                  <>
                    <span aria-hidden="true" className="hidden text-muted-foreground md:inline">·</span>
                    <span className="min-w-0 truncate font-ui text-sm text-muted-foreground" title={chapterTitle}>
                      {chapterTitle}
                    </span>
                  </>
                )}
              </div>
              <HelpPopover pageStyle={pageStyle} inert={phone && contentsOpen} />
              <ReaderTypeSettings pageStyle={pageStyle} pageStylePreference={pageStylePreference} onPageStyleChange={choosePageStyle}
                size={typeSize} onSizeChange={changeTypeSize} pageWidth={phone ? undefined : { value: pageWidth, onChange: changePageWidth }}
                inert={phone && contentsOpen} />
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className={`${layout.underlineControl} relative size-11 cursor-pointer justify-self-end text-index-blue hover:bg-transparent hover:text-index-blue dark:hover:bg-transparent`}
                inert={phone && contentsOpen}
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

          {directionSaveFailed && (
            <p role="alert" className="px-4 text-center text-sm text-destructive">
              {m.reader.footer.swapSaveError}
            </p>
          )}

          {failed && (
            <div inert={phone && contentsOpen} role="alert" className="flex items-center justify-center gap-3 px-4 py-1 text-sm">
              {stage === "saving" ? m.reader.footer.saveFailed : stage === "aligning"
                ? m.reader.footer.alignFailed : m.reader.footer.translationFailed}
              <button type="button" onClick={retry} className="underline">{m.reader.footer.retry}</button>
            </div>
          )}

          <div inert={phone && contentsOpen} className="min-h-0 flex-1 overflow-hidden">
            <div className="mx-auto h-full w-full max-w-[90rem] overflow-hidden">
              <ReaderShell
                srcLang={document?.srcLang ?? prefSrcLang ?? "en"}
                srcLangReady={document != null && !!tgtLang && !prefsLoading}
                tgtLang={tgtLang}
                langLabels={m.langs}
                isSwapped={isSwapped}
                expandedPane={expandedPane}
                setExpandedPane={setExpandedPane}
                onSwapSides={swapStudyLanguage}
                documentId={document?.documentId ?? null}
                currentPage={currentPage}
                documentImages={document?.images ?? []}
                session={session}
                translation={translation}
                loading={prefsLoading || !currentPage}
                checkingSaved={!failed && !session && !translation && (stage === "loading" || stage === "idle" || stage === "refreshing")}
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
            </div>
          </div>

        </div>
      </div>

      <Toaster
        position="bottom-right"
        duration={2500}
        visibleToasts={1}
        style={{ width: "min(22rem, calc(100vw - 2rem))", left: "auto", right: "1rem" }}
        toastOptions={{
          className: "font-ui",
          style: { width: "max-content", maxWidth: "100%", left: "auto", right: 0, borderRadius: 0 },
        }}
      />
    </div>
  );
}
