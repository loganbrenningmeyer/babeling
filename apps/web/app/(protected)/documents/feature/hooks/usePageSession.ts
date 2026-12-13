"use client";

import { useCallback, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { initialPageState, PageSession, ReaderAlignmentQueue } from "../lib/pageSession";
import type { SavedPage } from "../types/document";

const emptySubscribe = () => () => {};
const emptySnapshot = () => initialPageState;
const ignoreUpdate = () => {};

export function usePageSession(
  page: SavedPage | null,
  srcLang: string | undefined,
  tgtLang: string,
  loadNextPage: (signal: AbortSignal) => Promise<SavedPage | null>,
  catalogBookId: string | null | undefined,
  userId: string | null | undefined,
) {
  const cache = useMemo(() => userId ? new Map<string, PageSession>() : null, [userId]);
  const [alignments] = useState(() => new ReaderAlignmentQueue());
  const getEntry = useCallback((page: SavedPage) => {
    if (!cache || !srcLang || !tgtLang) return null;
    const key = `${page.id}|${srcLang}|${tgtLang}`;
    let current = cache.get(key);
    if (!current) {
      current = new PageSession({ documentPageId: page.id, srcLang, tgtLang }, page.srcText, alignments, catalogBookId);
      cache.set(key, current);
    }
    return current;
  }, [cache, alignments, srcLang, tgtLang, catalogBookId]);
  const entry = useMemo(() => page && getEntry(page), [page, getEntry]);
  const state = useSyncExternalStore(
    entry?.subscribe ?? emptySubscribe, entry?.snapshot ?? emptySnapshot, emptySnapshot,
  );
  useEffect(() => {
    if (entry) void entry.load();
  }, [entry]);

  const [ahead, setAhead] = useState<{ owner: PageSession; next: PageSession }>();

  // Keep the same lookahead alive as the visible page goes from aligning to saved.
  const canPrepareNext = !state.failed && (
    state.stage === "aligning" || state.stage === "saving" || state.stage === "ready"
  );
  useEffect(() => {
    if (!entry || !canPrepareNext) return;
    const controller = new AbortController();
    void loadNextPage(controller.signal).then(next => {
      if (!next || controller.signal.aborted) return;
      const candidate = getEntry(next);
      if (!candidate) return;
      setAhead({ owner: entry, next: candidate });
      void candidate.load(controller.signal);
    }).catch(() => {
      // A normal page turn retries a failed speculative document fetch.
    });
    return () => controller.abort();
  }, [entry, canPrepareNext, getEntry, loadNextPage]);

  const next = canPrepareNext && ahead?.owner === entry ? ahead?.next : undefined;
  const upcoming = useSyncExternalStore(
    next?.observe ?? emptySubscribe, next?.snapshot ?? emptySnapshot, emptySnapshot,
  );
  const nextAlignment = upcoming.stage === "ready" && !upcoming.failed
    ? upcoming.session?.alignment : undefined;

  return { ...state, nextAlignment, retranslate: () => void entry?.retranslate(), retry: () => void entry?.load(), updateCachedUi: entry?.updateUi ?? ignoreUpdate };
}
