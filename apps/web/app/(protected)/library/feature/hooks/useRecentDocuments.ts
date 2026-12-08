"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { getRecentDocuments } from "@/app/(protected)/library/feature/api/documents";
import type { LibraryDocument } from "@/app/(protected)/library/feature/types/document";


/**************************
 * `useRecentDocuments()`
 * -- Hook to fetch all of user's library documents
 **************************/
export function useRecentDocuments(args?: { limit?: number | null }) {
  const limit = args?.limit ?? null;

  const [documents, setDocuments] = useState<LibraryDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Prevent older requests from winning
  const requestIdRef = useRef(0);

  const load = useCallback(async () => {
    const reqId = ++requestIdRef.current;
    setLoading(true);
    setError(null);

    try {
      const res = await getRecentDocuments({ limit });

      if (requestIdRef.current !== reqId) return;
      setDocuments(res.documents);

    } catch (error) {
      if (requestIdRef.current !== reqId) return;

      setDocuments([]);
      setError(error instanceof Error ? error.message : "Failed to load recent documents");

    } finally {
      if (requestIdRef.current === reqId) {
        setLoading(false);
      }
    }
  }, [limit]);

  useEffect(() => {
    void load();
  }, [load]);

  // Feed the card's resolved resume language back into the library sort.
  const updateLatestLanguage = useCallback((id: number, latestTgtLang: string | null) => {
    setDocuments((current) => current.map((doc) => doc.id === id ? { ...doc, latestTgtLang } : doc));
  }, []);

  return {
    updateLatestLanguage,
    documents,
    loading,
    error,
    reload: load,
    updateTitle: (id: number, title: string) => setDocuments((current) =>
      current.map((doc) => doc.id === id ? { ...doc, title } : doc)),
    removeDocument: (id: number, language?: string) => {
      if (language) void load();
      else setDocuments(current => current.filter(doc => doc.id !== id));
    },
  };
}
