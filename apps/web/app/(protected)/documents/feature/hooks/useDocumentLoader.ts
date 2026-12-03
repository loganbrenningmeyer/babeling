"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useRef, useState } from "react";
import { getDocumentById } from "../api/documents";
import { takeUpload } from "../lib/uploadHandoff";
import type { LoadedDocument } from "../types/document";

export function useDocumentLoader(documentId: number | null, pageNumber: number) {
  const { userId } = useAuth();
  const scope = userId && documentId != null ? `${userId}/${documentId}` : null;
  const cache = useRef(new Map<number, LoadedDocument>());
  const [result, setResult] = useState<{
    scope: string;
    document: LoadedDocument;
  } | null>(null);
  const [failure, setFailure] = useState<{ key: string; message: string } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const key = `${scope}/${pageNumber}/${attempt}`;

  const cachedScope = useRef<string | null>(null);

  useEffect(() => {
    if (!userId || !scope || documentId == null) return;
    if (cachedScope.current !== scope) {
      cache.current.clear();
      cachedScope.current = scope;
    }
    const controller = new AbortController();
    const cached = cache.current.get(pageNumber)
      ?? (pageNumber === 1 ? takeUpload(userId, documentId) : null);
    if (cached) cache.current.set(pageNumber, cached);
    const request = cached ? Promise.resolve(cached) : getDocumentById(documentId, pageNumber, controller.signal);
    request.then(document => {
      if (controller.signal.aborted) return;
      cache.current.set(pageNumber, document);
      setFailure(null);
      setResult({ scope, document });
    }).catch((error: Error) => {
      if (!controller.signal.aborted) setFailure({ key, message: error.message });
    });
    return () => controller.abort();
  }, [userId, scope, documentId, pageNumber, key]);

  return {
    document: result && result.scope === scope ? result.document : null,
    retry: () => setAttempt(n => n + 1),
    error: failure?.key === key ? failure.message : null,
  };
}
