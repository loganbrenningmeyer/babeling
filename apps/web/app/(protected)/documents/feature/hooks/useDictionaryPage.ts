"use client";
import { useEffect, useState } from "react";
import type { AlignmentPayload } from "../types/pageTranslation";
import type { DictionaryPage } from "../components/Annotate/DictionaryCard";
import { loadDictionaryPage } from "../lib/dictionaryPage";

export function useDictionaryPage(
  page: AlignmentPayload | undefined,
  swapped: boolean,
  lang: string,
  reference: string,
  nextPage?: AlignmentPayload,
  guestUrl?: string,
) {
  const [resolved, setResolved] = useState<{
    page: AlignmentPayload;
    key: string;
    data: DictionaryPage | null;
  }>();
  const [attempt, setAttempt] = useState(0);
  const key = JSON.stringify([swapped, lang, reference, attempt]);
  useEffect(() => {
    if (!page || !lang || !reference) return;
    let current = true;
    loadDictionaryPage(page, swapped, lang, reference, guestUrl).then(
      (data) => {
        if (current) setResolved({ page, key, data });
      },
      () => {
        if (current) setResolved({ page, key, data: null });
      }
    );
    return () => {
      current = false;
    };
  }, [page, swapped, lang, reference, key, guestUrl]);
  const visible = resolved && resolved.page === page && resolved.key === key
    ? resolved.data : undefined;

  // Give the visible lookup priority. On a quick page turn, leave an already
  // started request running so the new visible page can join it.
  useEffect(() => {
    if (!visible || !nextPage) return;
    const study = swapped ? nextPage.src : nextPage.tgt;
    if (study.words.length) void loadDictionaryPage(nextPage, swapped, lang, reference);
  }, [visible, nextPage, swapped, lang, reference]);

  return { entries: visible, retry: () => setAttempt(n => n + 1) };
}
