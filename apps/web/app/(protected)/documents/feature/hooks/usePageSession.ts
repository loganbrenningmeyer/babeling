"use client";

import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { initialPageState, PageSession } from "../lib/pageSession";
import type { SavedPage } from "../types/document";

const emptySubscribe = () => () => {};
const emptySnapshot = () => initialPageState;
const ignoreUpdate = () => {};

export function usePageSession(page: SavedPage | null, srcLang: string | undefined, tgtLang: string) {
  const [cache] = useState(() => new Map<string, PageSession>());
  const entry = useMemo(() => {
    if (!page || !srcLang || !tgtLang) return null;
    const key = `${page.id}|${srcLang}|${tgtLang}`;
    let current = cache.get(key);
    if (!current) {
      current = new PageSession({ documentPageId: page.id, srcLang, tgtLang }, page.srcText);
      cache.set(key, current);
    }
    return current;
  }, [cache, page, srcLang, tgtLang]);
  const state = useSyncExternalStore(
    entry?.subscribe ?? emptySubscribe, entry?.snapshot ?? emptySnapshot, emptySnapshot,
  );
  useEffect(() => {
    if (entry?.snapshot().stage === "idle") void entry.load();
  }, [entry]);

  return { ...state, retranslate: () => void entry?.retranslate(), retry: () => void entry?.load(), updateCachedUi: entry?.updateUi ?? ignoreUpdate };
}
