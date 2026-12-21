"use client";

import { timedFetch } from "../../../../../lib/timedFetch";
import { useRouter } from "next/navigation";
import useSWR from "swr";
import { openEdition } from "@/app/(protected)/browse/open";
import { saveStudyDirection } from "@/app/(protected)/documents/feature/api/documents";
import { saveReadProgress } from "@/app/(protected)/documents/feature/api/readProgress";
import { useMessages } from "@/app/hooks/useMessages";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { importLanguages } from "@/lib/langs";
import { readingHref } from "../utils/translations";
import { readingLanguages, type LibraryWork } from "../utils/works";
import { ReadingMenu, type ReadingPair } from "./ReadingMenu";

async function fetchPairs(url: string): Promise<Record<string, ReadingPair[]>> {
  const response = await timedFetch(url);
  if (!response.ok) throw new Error("Could not load the published language pairs");
  return response.json();
}

export function LibraryReadingMenu({ work, cover }: { work: LibraryWork; cover?: boolean }) {
  const router = useRouter();
  const { browse } = useMessages();
  const preferences = useUserPreferences();
  const { catalogBookId, srcLang } = work.recent;
  const { data, error, isLoading, mutate } = useSWR(catalogBookId ? "/api/catalog/pairs" : null, fetchPairs);
  const saved = work.readings.map(bookmark => {
    const { reading, reference } = readingLanguages(bookmark.document, bookmark, preferences);
    return {
      reading,
      reference: reference === reading ? undefined : reference,
      page: bookmark.folio ?? bookmark.currentPageNumber,
      href: readingHref(bookmark.document.id, bookmark),
    };
  });
  const choices = importLanguages(work.recent.sourceKind, srcLang);
  const available = catalogBookId ? data?.[catalogBookId] ?? [] : choices.flatMap(language =>
    language === srcLang ? [] : [
      { reading: srcLang, reference: language },
      { reading: language, reference: srcLang },
    ]
  );

  async function choose(pair: ReadingPair) {
    const existing = work.readings.find(bookmark => {
      const { srcLang: source } = bookmark.document;
      return (source === pair.reading && bookmark.tgtLang === pair.reference)
        || (source === pair.reference && bookmark.tgtLang === pair.reading);
    });
    if (catalogBookId && !existing) {
      const result = await openEdition(catalogBookId, pair.reading, pair.reference)
        .catch(() => { throw new Error(browse.requestFailed); });
      if (!result.href) throw new Error(browse[result.error ?? "openFailed"]);
      router.push(result.href);
      return;
    }

    const document = existing?.document ?? work.recent;
    const studyOriginal = document.srcLang === pair.reading;
    const tgtLang = studyOriginal ? pair.reference : pair.reading;
    try {
      await saveStudyDirection(document.id, studyOriginal, tgtLang);
      const page = existing?.currentPageNumber ?? (await saveReadProgress({
        documentId: document.id, tgtLang, currentPageNumber: 1, createOnly: true,
      })).current_page_number;
      router.push(readingHref(document.id, { tgtLang, currentPageNumber: page }));
    } catch {
      throw new Error(browse.requestFailed);
    }
  }

  return (
    <ReadingMenu
      cover={cover}
      title={work.title}
      current={saved[0] ?? readingLanguages(work.recent, undefined, preferences)}
      saved={saved}
      available={available}
      loading={isLoading}
      retry={error && !data ? () => { void mutate().catch(() => {}); } : undefined}
      onChoose={choose}
    />
  );
}
