"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useAuth, useClerk } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import { Bookmark } from "lucide-react";
import actions from "@/app/(protected)/browse/ReadingInput.module.css";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
} from "@/components/ui/dialog";
import { openEdition } from "@/app/(protected)/browse/open";
import { readingSequence } from "@/app/(protected)/documents/feature/lib/readingView";
import ReaderPageClient from "@/app/(protected)/documents/[documentId]/ReaderPageClient";
import { saveStudyDirection } from "@/app/(protected)/documents/feature/api/documents";
import { saveReadProgress } from "@/app/(protected)/documents/feature/api/readProgress";
import {
  makeEmptyReaderSession,
  makeReaderSession,
} from "@/app/(protected)/documents/feature/lib/session";
import type { UiUpdate } from "@/app/(protected)/documents/feature/lib/pageSession";
import type {
  LoadedDocument,
  LoadedDocumentDTO,
} from "@/app/(protected)/documents/feature/types/document";
import type { AlignmentPayload } from "@/app/(protected)/documents/feature/types/pageTranslation";
import type { ReaderSession } from "@/app/(protected)/documents/feature/types/readerSession";
import {
  GuestAccess,
  intentKey,
  readIntent,
  type ReaderAction,
  type ReadingIntent,
} from "../guestAccess";

export type PublishedPage = {
  document: LoadedDocumentDTO;
  reference: string;
  alignment: AlignmentPayload | null;
};

type Props = {
  book: string;
  reading: string;
  reference: string;
  page: number;
  document: LoadedDocument;
  translatedText: string;
  alignment: AlignmentPayload | null;
  resume?: string;
};

export function GuestReader({
  book,
  reading,
  reference,
  page,
  document: edition,
  translatedText,
  alignment,
  resume,
}: Props) {
  const router = useRouter();
  const clerk = useClerk();
  const { isSignedIn } = useAuth();
  const sequence = readingSequence(edition.totalPages, edition.readingView);
  const current = edition.pages[0];
  const session = useMemo(
    () =>
      alignment
        ? makeReaderSession({
            srcText: current.srcText,
            tgtText: translatedText,
            alignment,
          })
        : current.srcText
          ? null
          : makeEmptyReaderSession(),
    [alignment, current, translatedText]
  );
  const [reveal, setReveal] = useState<{
    base: ReaderSession;
    ui: ReaderSession["ui"];
  }>();
  const updateUi = useCallback(
    (update: UiUpdate) => {
      if (!session) return;
      setReveal((previous) => {
        const ui = previous?.base === session ? previous.ui : session.ui;
        return {
          base: session,
          ui: typeof update === "function" ? update(ui) : update,
        };
      });
    },
    [session]
  );
  const pageUrl = useCallback(
    (n: number) =>
      `/read/${encodeURIComponent(book)}?${new URLSearchParams({ reading, reference, page: String(n) })}`,
    [book, reading, reference]
  );
  const published = useMemo(
    () => ({
      document: edition,
      reference,
      session:
        session && reveal?.base === session
          ? { ...session, ui: reveal.ui }
          : session,
      updateUi,
      setPage: (n: number) => router.replace(pageUrl(n), { scroll: false }),
    }),
    [edition, reference, session, reveal, updateUi, router, pageUrl]
  );
  const [exitUrl, setExitUrl] = useState<string | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const started = useRef<string | null>(null);
  const historyExit = useRef(false);

  const request = useCallback(
    (action: ReaderAction) => {
      const nonce = crypto.randomUUID();
      const intent: ReadingIntent = {
        nonce,
        documentId: edition.documentId,
        pageId: current.id,
        reference,
        action,
      };
      let destination = pageUrl(page);
      try {
        sessionStorage.setItem(intentKey, JSON.stringify(intent));
        destination += "&resume=" + nonce;
      } catch {
        /* Authentication can still return to this page without stored intent. */
      }
      setExitUrl(null);
      clerk.openSignIn({
        forceRedirectUrl: destination,
        signUpForceRedirectUrl: destination,
      });
    },
    [clerk, current.id, edition.documentId, page, pageUrl, reference]
  );

  useEffect(() => {
    if (!isSignedIn) return;
    const key = [current.id, reference, resume, attempt].join("/");
    if (started.current === key) return;
    started.current = key;
    const pending = readIntent(resume);
    const intent =
      pending?.pageId === current.id &&
      pending.documentId === edition.documentId &&
      pending.reference === reference
        ? pending
        : null;
    async function continueReading() {
      const opened = await openEdition(
        book,
        reading,
        reference,
        edition.documentId
      );
      if (!opened.href) throw new Error("Could not open edition");
      await saveReadProgress({
        documentId: edition.documentId,
        tgtLang: reference,
        currentPageNumber: page,
      });
      if (intent && "swapped" in intent.action && !intent.action.swapped) {
        await saveStudyDirection(edition.documentId, false, reference);
      }
      if (intent?.action.kind === "leave") {
        const target = new URL(intent.action.destination, location.origin);
        if (target.origin === location.origin) {
          sessionStorage.removeItem(intentKey);
          router.replace(target.pathname + target.search + target.hash);
          return;
        }
      }
      const params = new URLSearchParams({
        tgt: reference,
        page: String(page),
      });
      if (intent) params.set("resume", intent.nonce);
      router.replace(`/documents/${edition.documentId}?${params}`);
    }
    void continueReading().catch(() => setError(true));
  }, [
    attempt,
    book,
    current.id,
    edition.documentId,
    isSignedIn,
    page,
    reading,
    reference,
    resume,
    router,
  ]);

  // Offer to keep a meaningful page position on ordinary in-app departures.
  // Modified clicks, page turns, reloads and closing the tab keep browser behavior.
  useEffect(() => {
    if (isSignedIn) return;
    function onLink(event: MouseEvent) {
      if (
        event.button ||
        event.ctrlKey ||
        event.shiftKey ||
        event.metaKey ||
        event.altKey ||
        event.defaultPrevented
      )
        return;
      const anchor =
        event.target instanceof Element &&
        event.target.closest<HTMLAnchorElement>("a[href]");
      if (
        !anchor ||
        anchor.closest(".cl-modalContent") ||
        anchor.target === "_blank" ||
        anchor.hasAttribute("download")
      )
        return;
      const url = new URL(anchor.href);
      if (url.origin !== location.origin || url.pathname === location.pathname)
        return;
      event.preventDefault();
      event.stopPropagation();
      historyExit.current = false;
      setExitUrl(url.pathname + url.search + url.hash);
    }
    document.addEventListener("click", onLink, true);
    const nav = (window as Window & { navigation?: EventTarget }).navigation;
    function onTraverse(event: Event) {
      const move = event as Event & {
        navigationType: string;
        destination: { url: string };
      };
      if (move.navigationType !== "traverse" || !move.cancelable) return;
      const url = new URL(move.destination.url);
      if (url.origin !== location.origin || url.pathname === location.pathname)
        return;
      move.preventDefault();
      historyExit.current = true;
      setExitUrl(url.pathname + url.search + url.hash);
    }
    nav?.addEventListener("navigate", onTraverse);
    return () => {
      document.removeEventListener("click", onLink, true);
      nav?.removeEventListener("navigate", onTraverse);
    };
  }, [isSignedIn]);

  return (
    <div
      data-document-reader
      className="relative h-full overflow-hidden bg-background"
    >
      <GuestAccess.Provider
        value={{
          request,
          imageBase: `/api/catalog/${encodeURIComponent(book)}/editions/${encodeURIComponent(reading)}/images`,
        }}
      >
        <ReaderPageClient
          documentId={String(edition.documentId)}
          published={published}
        />
      </GuestAccess.Provider>
      {(!session || error) && (
        <div
          role="status"
          className="absolute bottom-12 left-1/2 -translate-x-1/2 border bg-background p-3"
        >
          {error ? (
            <>
              Couldn’t save your place.{" "}
              <button
                className="underline"
                onClick={() => {
                  setError(false);
                  setAttempt((n) => n + 1);
                }}
              >
                Retry
              </button>
            </>
          ) : (
            <button
              className="underline"
              onClick={() => request({ kind: "continue" })}
            >
              Sign in to prepare this bilingual page
            </button>
          )}
        </div>
      )}
      <Dialog
        open={exitUrl !== null}
        onOpenChange={(open) => {
          if (!open) setExitUrl(null);
        }}
      >
        <DialogContent className="max-h-[90dvh] overflow-y-auto gap-0 rounded-none border-border-strong bg-card p-0 sm:max-w-md">
          <div className="flex items-center gap-2 border-b border-border px-5 py-4 pr-14">
            <Bookmark aria-hidden="true" className="size-5 shrink-0 text-index-blue" />
            <DialogTitle className="type-shelf-title">Save your place?</DialogTitle>
          </div>
          <DialogDescription className="grid gap-1 px-5 py-5 text-foreground">
            <cite className="type-book-title break-words">{edition.title}</cite>
            <span className="type-metadata text-muted-foreground">Page {sequence.indexOf(page) + 1} of {sequence.count}</span>
          </DialogDescription>
          <DialogFooter className="gap-2 border-t border-border px-4 py-3 sm:justify-end">
            <button
              type="button"
              className={actions.cancelAction}
              style={{ color: "var(--destructive)" }}
              onClick={() => {
                if (exitUrl) {
                  if (historyExit.current) router.replace(exitUrl);
                  else router.push(exitUrl);
                }
                setExitUrl(null);
              }}
            >
              Leave without saving
            </button>
            <button
              type="button"
              className={actions.selectAction}
              onClick={() => {
                if (exitUrl) request({ kind: "leave", destination: exitUrl });
              }}
            >
              Sign in and save
            </button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
