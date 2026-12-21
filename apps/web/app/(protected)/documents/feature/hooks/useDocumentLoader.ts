"use client";

import { useAuth } from "@clerk/nextjs";
import { useCallback, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { ReaderDocumentCache } from "../lib/readerDocumentCache";

const emptySubscribe = () => () => {};
const emptySnapshot = () => null;

export function useDocumentLoader(documentId: number | null, pageNumber: number) {
  const { userId } = useAuth();
  const cache = useMemo(() => userId && documentId != null ? new ReaderDocumentCache(userId, documentId) : null,
    [userId, documentId]);
  const [failure, setFailure] = useState<{ key: string; message: string } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const key = `${userId}/${documentId}/${pageNumber}/${attempt}`;
  const snapshot = useCallback(() => cache?.snapshot(pageNumber) ?? null, [cache, pageNumber]);
  const document = useSyncExternalStore(cache?.subscribe ?? emptySubscribe, snapshot, emptySnapshot);

  useEffect(() => () => cache?.cancelPending(), [cache]);
  useEffect(() => {
    if (!cache) return;
    let active = true;
    void cache.load(pageNumber).then(() => {
      if (active) setFailure(null);
    }).catch((error: unknown) => {
      const message = error instanceof Error ? error.message : "";
      if (active) setFailure({ key, message: message === "auth" || message === "missing" ? message : "book" });
    });
    return () => { active = false; };
  }, [cache, pageNumber, key]);

  const totalPages = document?.totalPages ?? 0;
  const loadNextPage = useCallback(async (signal: AbortSignal) => {
    if (!cache || signal.aborted || pageNumber >= totalPages) return null;
    let next = pageNumber + 1;
    while (document?.readingView?.skip.includes(next)) next++;
    if (next > totalPages) return null;
    const loaded = await cache.load(next);
    if (signal.aborted) return null;
    return loaded.pages.find(page => page.pageNumber === next) ?? null;
  }, [cache, pageNumber, totalPages, document?.readingView]);

  return {
    document,
    userId,
    loadNextPage,
    retry: () => setAttempt(n => n + 1),
    error: failure?.key === key ? failure.message : null,
  };
}
