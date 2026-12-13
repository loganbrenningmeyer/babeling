"use client";
import { useEffect, useState } from "react";
import type { AlignmentPayload } from "../types/pageTranslation";
import type { DictionaryPage } from "../components/Annotate/DictionaryCard";
import { dictionaryRequest } from "../lib/dictionaryPage";

// A cached session owns its page data. Don't retain pages after eviction.
const pages = new WeakMap<
  AlignmentPayload,
  Map<string, Promise<DictionaryPage>>
>();

export function useDictionaryPage(
  page: AlignmentPayload | undefined,
  swapped: boolean,
  lang: string,
  reference: string
) {
  const [resolved, setResolved] = useState<{
    page: AlignmentPayload;
    key: string;
    data: DictionaryPage | null;
  }>();
  const key = JSON.stringify([swapped, lang, reference]);
  useEffect(() => {
    if (!page || !lang || !reference) return;
    let current = true;
    const cache = pages.get(page) ?? new Map<string, Promise<DictionaryPage>>();
    pages.set(page, cache);
    let task = cache.get(key);
    if (!task) {
      const query = new URLSearchParams({ lang, reference });
      task = fetch(`/api/reader-dictionary?${query}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(dictionaryRequest(page, swapped)),
        cache: "no-store",
      }).then((response) => {
        if (!response.ok) throw new Error("Dictionary unavailable");
        return response.json() as Promise<DictionaryPage>;
      });
      cache.set(key, task);
    }
    task.then(
      (data) => {
        if (current) setResolved({ page, key, data });
      },
      () => {
        if (cache.get(key) === task) cache.delete(key);
        if (current) setResolved({ page, key, data: null });
      }
    );
    return () => {
      current = false;
    };
  }, [page, swapped, lang, reference, key]);
  return resolved && resolved.page === page && resolved.key === key
    ? resolved.data
    : undefined;
}
