import { useEffect, useState } from "react";
import { timedFetch } from "@/lib/timedFetch";
import { ARABIC_BETA } from "@/types/langs";
import type { ArabicReading } from "@/app/hooks/usePronunciation";
import type { DictionaryPage } from "../../documents/feature/components/Annotate/DictionaryCard";
import type { LibraryGlossaryItem } from "../../library/feature/types/glossaryItem";

// Use the original aligned reference tokens to rank the exact spelling being
// spoken. A saved lemma and the inflected form need independent dictionary IDs.
export function useVocabularyReading(item?: LibraryGlossaryItem, spelling?: string) {
  const [result, setResult] = useState<{ item: LibraryGlossaryItem; spelling: string; sound: ArabicReading }>();
  useEffect(() => {
    if (!ARABIC_BETA || item?.tgtLang !== "ar" || !spelling || /\s/u.test(spelling)) return;
    const controller = new AbortController();
    const { src } = item.definition.contextAlignment.sentence;
    const query = new URLSearchParams({ lang: "ar", reference: item.srcLang });
    void timedFetch(`/api/reader-dictionary?${query}`, {
      method: "POST",
      signal: controller.signal,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        study: { words: [spelling], spaces: [""] },
        translation: { words: src.words, spaces: src.spaces },
        links: { 0: src.highlightedLocalWordIds },
        groups: {},
      }),
    }).then(async response => {
      if (!response.ok) return;
      const page: DictionaryPage = await response.json();
      const sound = page.words[0]?.pronunciation;
      if (sound && !controller.signal.aborted) setResult({ item, spelling, sound });
    }).catch(() => {
      // Keep the card usable without guessing at an unverified pronunciation.
    });
    return () => controller.abort();
  }, [item, spelling]);
  return result && result.item === item && result.spelling === spelling ? result.sound : undefined;
}
