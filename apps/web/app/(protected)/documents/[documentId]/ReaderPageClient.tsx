"use client";

import { useState, useMemo, useCallback, useEffect, useLayoutEffect, useRef } from "react";
import Image from "next/image";
import { useRouter } from "next/navigation";

import { ReaderShell } from "../feature/components/ReaderShell";
import { TOCSheet } from "../feature/components/Navigation/TOCSheet";
import { ReaderPracticeDialog } from "../feature/components/Practice/ReaderPracticeDialog";

import { BlurMode } from "../feature/types/blur";

import { useUserPreferences } from "@/components/UserPreferencesProvider";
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
import { usePagePracticeItems } from "../feature/hooks/usePagePracticeItems";

// Search Params type
type SP = Record<string, string | string[] | undefined>;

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

  const currentSection = useMemo(() => {
    if (!document) return null;

    return getCurrentDisplaySection(pageIndex + 1, document.sections);
  }, [document, pageIndex]);

  const currentSectionTitle = currentSection?.title ?? null;

  const currentSectionParentTitle = useMemo(() => {
    if (!document || !currentSection) return null;

    return getSectionParent(currentSection, document.sections)?.title ?? null;
  }, [document, currentSection]);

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
    retranslate,
    updateCachedUi,
  } = usePageSession(currentPage, document?.srcLang, prefsLoading && !searchParams.tgt ? "" : tgtLang, loadNextPage);

  // -------------------------
  // Reader UI toggles
  // -------------------------
  const [blurMode, setBlurMode] = useState<BlurMode>("sentence");
  const [sourceBlurEnabled, setSourceBlurEnabled] = useState(true);
  const uiLang = toUiLang(prefUiLang);
  // isSwapped tells alignment, annotations and practice to use the original as study text.
  // If neither language matches the interface, study the requested translation.
  const studyOriginalByDefault = tgtLang.toLowerCase().split("-")[0] === uiLang
    && document?.srcLang.toLowerCase().split("-")[0] !== uiLang;
  const [directionOverride, setDirectionOverride] = useState<boolean | null | undefined>();
  const savedDirection = directionOverride === undefined ? document?.studyOriginal : directionOverride;
  const isSwapped = savedDirection ?? studyOriginalByDefault;
  const [savingDirection, setSavingDirection] = useState(false);
  const [directionSaveFailed, setDirectionSaveFailed] = useState(false);
  const [practiceOpen, setPracticeOpen] = useState(false);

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
    if (!document || prefsLoading || savingDirection) return;
    const next = !isSwapped;
    // Clear the saved override when the reader returns to the default direction.
    const override = next === studyOriginalByDefault ? null : next;
    interaction.onPopoverOpenChange(false);
    setSavingDirection(true);
    setDirectionSaveFailed(false);
    setDirectionOverride(override);
    try {
      await saveStudyDirection(document.documentId, override);
    } catch {
      setDirectionOverride(directionOverride);
      setDirectionSaveFailed(true);
    } finally {
      setSavingDirection(false);
    }
  }

  // -------------------------
  // Page practice items
  // -------------------------
  const {
    practiceItems,
    loading: practiceLoading,
    hasMoreItems: hasMorePracticeItems,
    reload: reloadPracticeItems,
  } = usePagePracticeItems({
    open: practiceOpen,
    session,
    documentId: document?.documentId ?? null,
    documentTitle: document?.title ?? "",
    pageId: currentPage?.id ?? null,
    srcLang: document?.srcLang ?? prefSrcLang ?? "en",
    tgtLang,
    uiLang,
    isSwapped,
    maxNewItems: 10,
  });

  // -------------------------
  // Page navigation => update URL
  // -------------------------

  const blurSyncKeyRef = useRef<string | null>(null);
  const headerMetaRef = useRef<HTMLDivElement | null>(null);
  const [headerMetaWidth, setHeaderMetaWidth] = useState(0);

  useEffect(() => {
    const headerMeta = headerMetaRef.current;
    if (!headerMeta) return;

    const syncWidth = () => {
      setHeaderMetaWidth(headerMeta.getBoundingClientRect().width);
    };

    syncWidth();

    const observer = new ResizeObserver(syncWidth);
    observer.observe(headerMeta);

    return () => {
      observer.disconnect();
    };
  }, []);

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

  useEffect(() => {
    if (!practiceOpen) return;
    if (!interaction.popoverOpen) return;

    interaction.onPopoverOpenChange(false);
  }, [practiceOpen, interaction]);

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
      if (practiceOpen) return;
      if (interaction.popoverOpen) return;

      const isArrow = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key);
      if (!isArrow) return;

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
  }, [practiceOpen, interaction, onPrevPage, onNextPage]);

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
    <div role="alert" className="flex items-center gap-3 p-4 text-sm">
      {documentError}
      <button type="button" onClick={retryDocument} className="underline">{m.reader.footer.retry}</button>
    </div>
  );

  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden">
      <div className="relative h-20 shrink-0 px-4">
        <div className="grid h-full grid-cols-[max-content_minmax(0,1fr)_max-content] items-center gap-4">
          {/* -------------------------
          * Left: TOC + Cover Image + Title/Author
          * ------------------------- */}
          <div ref={headerMetaRef} className="flex shrink-0 items-center">
            <TOCSheet 
              sections={document?.sections ?? []}
              documentTitle={document?.title ?? m.reader.toc.untitledDocument}
              documentAuthor={document?.author}
              srcLang={document?.srcLang ?? "en"}
              tgtLang={tgtLang}
              langLabels={m.langs}
              msgs={m.reader}
              currentPageNumber={pageIndex + 1}
              pageCount={pageCount}
              onSelectSection={(section) => setPage(section.firstPageNumber - 1)}
              onGoToPage={(pageNumber) => setPage(pageNumber - 1)}
            />
            <div className="ml-4 flex min-w-0 items-center gap-3">
              {/* -------------------------
              * Cover Image
              * ------------------------- */}
              {coverImageSrc ? (
                <Image
                  src={coverImageSrc}
                  alt={
                    document?.title
                      ? `${document.title} cover`
                      : "Document cover"
                  }
                  width={36}
                  height={48}
                  unoptimized
                  className="h-12 w-9 shrink-0 rounded-sm border border-border/60 object-cover shadow-sm"
                />
              ) : null}
              {/* -------------------------
              * Title / Author
              * ------------------------- */}
              <div className="flex min-w-0 flex-col">
                <span className="truncate font-reading text-md font-bold leading-tight">
                  {document?.title ?? ""}
                </span>

                {document?.author && (
                  <span className="truncate font-ui text-sm font-thin leading-tight text-muted-foreground">
                    {document.author}
                  </span>
                )}
              </div>
            </div>
          </div>

          {/* -------------------------
          * Center: Current Section
          * ------------------------- */}
          <div className="pointer-events-none min-w-0">
            {(currentSectionParentTitle || currentSectionTitle) ? (
              <div className="mx-auto flex max-w-[42rem] flex-col items-center justify-center">
                {currentSectionParentTitle ? (
                  <span className="block w-full truncate text-center font-ui text-xs tracking-[0.18em] text-muted-foreground uppercase">
                    {currentSectionParentTitle}
                  </span>
                ) : null}
                {currentSectionTitle ? (
                  <span className="block w-full truncate text-center font-reading text-lg font-semibold text-foreground">
                    {currentSectionTitle}
                  </span>
                ) : null}
              </div>
            ) : null}
          </div>

          <div
            aria-hidden="true"
            className="shrink-0"
            style={{ width: `${headerMetaWidth}px` }}
          />
        </div>
      </div>

      <div aria-hidden="true" className="shrink-0 border-b-2 border-border" />

      {directionSaveFailed && (
        <p role="alert" className="px-4 text-center text-sm text-destructive">
          {m.reader.footer.swapSaveError}
        </p>
      )}

      {failed && (
        <div role="alert" className="flex items-center justify-center gap-3 px-4 py-1 text-sm">
          {stage === "saving" ? m.reader.footer.saveFailed : stage === "aligning"
            ? m.reader.footer.alignFailed : m.reader.footer.translationFailed}
          <button type="button" onClick={retry} className="underline">{m.reader.footer.retry}</button>
        </div>
      )}

      <div className="min-h-0 flex-1 overflow-hidden">
        <div className="mx-auto h-full w-full max-w-[90rem] overflow-hidden">
          <ReaderShell
            srcLang={document?.srcLang ?? prefSrcLang ?? "en"}
            srcLangReady={document != null && !prefsLoading}
            tgtLang={tgtLang}
            langLabels={m.langs}
            isSwapped={isSwapped}
            onSwapSides={swapStudyLanguage}
            savingDirection={savingDirection}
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
            onRetranslate={retranslate}
            canRetranslate={stage === "ready" && Boolean(currentPage?.srcText.trim())}
            refreshing={stage === "refreshing" && !failed}
            onPrevPage={onPrevPage}
            onNextPage={onNextPage}
            onOpenPractice={() => setPracticeOpen(true)}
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

      <ReaderPracticeDialog
        open={practiceOpen}
        onOpenChange={setPracticeOpen}
        practiceItems={practiceItems}
        loading={practiceLoading}
        canRestart={hasMorePracticeItems}
        onRestart={reloadPracticeItems}
      />
    </div>
  );
}
