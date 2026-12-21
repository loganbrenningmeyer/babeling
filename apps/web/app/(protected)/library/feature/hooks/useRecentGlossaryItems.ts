"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { getRecentGlossaryItems } from "../api/glossaryItems";
import { LibraryGlossaryItem } from "../types/glossaryItem";


/**************************
 * `useRecentGlossaryItems()`
 * -- Hook to fetch user's recently saved glossary items up to a limit count
 **************************/
export function useRecentGlossaryItems(args?: { limit?: number | null }) {
  // The full library and smaller recent views share this loader.
  const limit = args?.limit ?? null;

  const [glossaryItems, setGlossaryItems] = useState<LibraryGlossaryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Prevent older requests from winning
  const requestIdRef = useRef(0);

  const load = useCallback(async (quiet = false) => {
    const reqId = ++requestIdRef.current;
    if (!quiet) setLoading(true);
    setError(null);

    try {
      const res = await getRecentGlossaryItems({ limit });

      if (requestIdRef.current !== reqId) return;
      setGlossaryItems(res.glossaryItems);

    } catch {
      if (requestIdRef.current !== reqId) return;

      if (!quiet) setError("Failed to load recent glossary items");

    } finally {
      if (requestIdRef.current === reqId) {
        setLoading(false);
      }
    }
  }, [limit]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (loading || error || !glossaryItems.some(item => item.reviewPending)) return;
    const timer = window.setTimeout(() => { void load(true); }, 8000);
    return () => window.clearTimeout(timer);
  }, [glossaryItems, loading, error, load]);

  return {
    glossaryItems,
    loading,
    error,
    reload: useCallback(() => load(), [load]),
  };
}
