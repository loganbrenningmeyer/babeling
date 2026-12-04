"use client";

import { type CSSProperties, useState, useMemo, useCallback, useEffect, useLayoutEffect, useSyncExternalStore, useRef } from "react";
import { Menu } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useRouter } from "next/navigation";

import { Toaster } from "@/components/ui/sonner";
import layout from "../feature/components/Reader/ReaderLayout.module.css";
import { ReaderTypeSettings, defaultTypeSize, minTypeSize, maxTypeSize } from "../feature/components/Reader/ReaderTypeSettings";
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
import { toUiLang } from "@/app/i18n/messages";
import { useReaderInteraction } from "../feature/hooks/useReaderInteraction";

// Search Params type
type SP = Record<string, string | string[] | undefined>;
type DirectionChoice = { override: boolean | null };

const phoneQuery = "(width < 48rem)";
function subscribeToViewport(update: () => void) {
  const query = window.matchMedia(phoneQuery);
  query.addEventListener("change", update);
  return () => query.removeEventListener("change", update);
}

export default function ReaderPageClient({
  documentId,
  searchParams,
}: {
  documentId: string;
  searchParams: SP;
}) {
  // -------------------------
  // Setup router / use UI language messages
  // -------------------------
  const router = useRouter();
  const m = useMessages();
  const { pageStyle, preference: pageStylePreference, choosePageStyle } = useReaderPageStyle();
  const [typeSize, setTypeSize] = useState(defaultTypeSize);
  useEffect(() => {
    try {
      const saved = Number(window.localStorage.getItem("babeling.readerTypeSize"));
      if (Number.isInteger(saved) && saved >= minTypeSize && saved <= maxTypeSize) setTypeSize(saved);
    } catch { /* The reader also works without browser storage. */ }
  }, []);

  function changeTypeSize(next: number) {
    setTypeSize(next);
    try {
      window.localStorage.setItem("babeling.readerTypeSize", String(next));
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

  const tgtLang =
    (typeof searchParams.tgt === "string" ? searchParams.tgt : null) ??
    prefTgtLang ??
    "es";

  const requestedPageNumber =
    typeof searchParams.page === "string" ? Number(searchParams.page) : 1;
  
  const requestedPage = Number.isFinite(requestedPageNumber)
    ? Math.max(1, Math.min(Math.floor(requestedPageNumber), Number.MAX_SAFE_INTEGER))
    : 1;
  const { document, loadNextPage, error: documentError, retry: retryDocument } = useDocumentLoader(docId, requestedPage);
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
  // Get document cover image from database
  // -- /api/documents/[documentId]/images/[coverImageId]
  // -------------------------
  const coverImageSrc =
    document?.documentId && document?.coverImageId
      ? `/api/documents/${document.documentId}/images/${document.coverImageId}`
      : null;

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
  } = usePageSession(currentPage, document?.srcLang, prefsLoading && !searchParams.tgt ? "" : tgtLang, loadNextPage);

  // -------------------------
  // Reader UI toggles
  // -------------------------
  const [blurMode, setBlurMode] = useState<BlurMode>("sentence");
  const [sourceBlurEnabled, setSourceBlurEnabled] = useState(true);
  const [expandedPane, setExpandedPane] = useState<ReaderPane | null>(null);
  const uiLang = toUiLang(prefUiLang);
  // isSwapped tells alignment and annotations to use the original as study text.
  // If neither language matches the interface, study the requested translation.
  const studyOriginalByDefault = tgtLang.toLowerCase().split("-")[0] === uiLang
    && document?.srcLang.toLowerCase().split("-")[0] !== uiLang;
  const [directionOverride, setDirectionOverride] = useState<boolean | null | undefined>();
  const savedDirection = directionOverride === undefined ? document?.studyOriginal : directionOverride;
  const isSwapped = savedDirection ?? studyOriginalByDefault;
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
    uiLang,
    sourceBlurEnabled,
    blurredSource,
    setBlurredSource,
    updateCachedUi,
  });

  async function swapStudyLanguage() {
    if (!document || prefsLoading) return;
    const pending = pendingDirection.current;
    const next = !(pending ? pending.override ?? studyOriginalByDefault : isSwapped);
    // Clear the saved override when the reader returns to the default direction.
    const override = next === studyOriginalByDefault ? null : next;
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
        await saveStudyDirection(document.documentId, choice.override);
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
  const anchorRef = useRef<{ row: HTMLElement; offset: number } | null>(null);

  function toggleContents(next: boolean) {
    const scroll = spreadRef.current?.querySelector<HTMLElement>("[data-reader-scroll]");
    if (scroll && !phone) {
      const top = scroll.getBoundingClientRect().top;
      const row = Array.from(scroll.querySelectorAll<HTMLElement>("[data-reading-row]")).find(r => r.getBoundingClientRect().bottom > top);
      anchorRef.current = row ? { row, offset: row.getBoundingClientRect().top - top } : null;
    }
    setContentsOpen(next);
  }

  useLayoutEffect(() => {
    const anchor = anchorRef.current;
    anchorRef.current = null;
    const scroll = spreadRef.current?.querySelector<HTMLElement>("[data-reader-scroll]");
    if (!anchor || !scroll) return;
    // Rewrapping earlier paragraphs should leave the visible passage at its prior offset.
    const observer = new ResizeObserver(() => {
      if (anchor.row.isConnected) scroll.scrollTop += anchor.row.getBoundingClientRect().top - scroll.getBoundingClientRect().top - anchor.offset;
    });
    observer.observe(scroll);
    const timer = window.setTimeout(() => observer.disconnect(), 350);
    return () => { observer.disconnect(); window.clearTimeout(timer); };
  }, [contentsOpen, pageIndex]);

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
      router.replace(`/documents/${docId}?${sp.toString()}`);
    },
    [router, docId, tgtLang]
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
  // Save read progress for user/document/tgtLang
  // -------------------------
  useEffect(() => {
    if (!document?.documentId) return;
    if (!tgtLang) return;
    if (!currentPage || pageCount <= 0) return;

    const currentPageNumber = pageIndex + 1;  // DB pages are 1-indexed

    const timer = window.setTimeout(() => {
      void saveReadProgress({
        documentId: document.documentId,
        tgtLang,
        currentPageNumber,
      }).catch((err) => {
        console.error("Failed to save read progress", err);
      });
    }, 500);

    return () => window.clearTimeout(timer);
  }, [document?.documentId, pageIndex, pageCount, tgtLang, currentPage])

  // -------------------------
  // basic error handling for now
  // -------------------------
  if (documentError) return (
    <div inert={phone && contentsOpen} role="alert" className="flex items-center gap-3 p-4 text-sm">
      {documentError}
      <button type="button" onClick={retryDocument} className="underline">{m.reader.footer.retry}</button>
    </div>
  );

  return (
    <div data-page-style={pageStyle} data-reader-maximized={maximized || undefined} className="h-full min-h-0 overflow-hidden">
      <div
      onKeyDown={e => { if (contentsOpen && e.key === "Escape" && !e.defaultPrevented && !interaction.popoverOpen) closeContents(); }}
      className={`relative grid h-full min-h-0 grid-rows-[minmax(0,1fr)] overflow-hidden [--contents-width:min(18rem,80vw)] md:[--contents-width:15rem] transition-[grid-template-columns] duration-300 ease-[cubic-bezier(.22,.74,.2,1)] motion-reduce:transition-none ${contentsOpen ? "grid-cols-[var(--contents-width)_100%] md:grid-cols-[var(--contents-width)_minmax(0,1fr)]" : "grid-cols-[0px_100%] md:grid-cols-[0px_minmax(0,1fr)]"}`}>
        <TOCSheet
          open={contentsOpen}
          sections={document?.sections ?? []}
          documentTitle={document?.title ?? m.reader.toc.untitledDocument}
          documentAuthor={document?.author}
          coverImageSrc={coverImageSrc}
          msgs={m.reader}
          currentPageNumber={pageIndex + 1}
          onSelectSection={(section) => { if (phone) closeContents(); setPage(section.firstPageNumber - 1); }}
        />
        <div ref={spreadRef} style={{ "--reader-type-size": `${typeSize / 16}rem` } as CSSProperties} className="flex min-h-0 min-w-0 flex-col overflow-hidden bg-background text-foreground">
          <div className={`${layout.titleFrame} mx-auto w-full max-w-[90rem] shrink-0`}>
            <div className={`${layout.titleBar} flex h-12 items-center gap-2`}>
              <Button ref={triggerRef} variant="ghost" size="icon-sm" title={m.reader.toc.contents}
                aria-label={m.reader.toc.contents} aria-controls="reader-contents" aria-expanded={contentsOpen}
                onClick={() => contentsOpen ? closeContents() : toggleContents(true)}
                className={`${layout.contentsTrigger} ${layout.underlineControl} relative cursor-pointer text-index-blue hover:bg-transparent hover:text-index-blue dark:hover:bg-transparent`}>
                <Menu color="var(--index-blue, #2148ac)" className="size-4" aria-hidden="true" />
              </Button>
              <div className="flex min-w-0 flex-1 items-baseline gap-2">
                <span className="min-w-0 truncate font-reading text-xl italic" title={document?.title}>
                  {document?.title ?? m.reader.toc.untitledDocument}
                </span>
                {chapterTitle && (
                  <>
                    <span aria-hidden="true" className="text-muted-foreground">·</span>
                    <span className="min-w-0 truncate font-ui text-sm text-muted-foreground" title={chapterTitle}>
                      {chapterTitle}
                    </span>
                  </>
                )}
              </div>
              <HelpPopover pageStyle={pageStyle} inert={phone && contentsOpen} />
              <ReaderTypeSettings pageStyle={pageStyle} pageStylePreference={pageStylePreference} onPageStyleChange={choosePageStyle} size={typeSize} onSizeChange={changeTypeSize} inert={phone && contentsOpen} />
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
                srcLangReady={document != null && !prefsLoading}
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
                activeStep={failed ? null
                  : stage === "translating" || stage === "aligning" ? stage
                  : stage === "saving" || stage === "ready" ? "complete" : null}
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
