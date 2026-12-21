import { readsOriginalByDefault, type ReadingPreferences } from "@/lib/langs";
import { displayGutenbergAuthor } from "@/app/(protected)/browse/feature/types/gutendex";
import type { LibraryDocument } from "../types/document";

export function groupLibraryWorks(documents: LibraryDocument[]) {
  const groups = new Map<string, LibraryDocument[]>();
  // The library response is normalized to most recently opened first.
  for (const document of documents) {
    const key = document.catalogBookId ? `book:${document.catalogBookId}` : `document:${document.id}`;
    const editions = groups.get(key);
    if (editions) editions.push(document);
    else groups.set(key, [document]);
  }
  return Array.from(groups, ([key, editions]) => {
    // Keep the latest actual position, including a deliberate move back to an earlier page.
    const positions = editions.flatMap(document => (document.bookmarks ?? []).map(bookmark => ({ document, ...bookmark })))
      .sort((a, b) => Date.parse(b.lastReadAt) - Date.parse(a.lastReadAt));
    const seen = new Set<string>();
    const readings = positions.filter(({ document, tgtLang }) => {
      if (document.catalogBookId && tgtLang === document.srcLang) return false;
      const pair = [document.srcLang, tgtLang].sort().join("/");
      if (seen.has(pair)) return false;
      seen.add(pair);
      return true;
    });
    const recent = readings[0]?.document ?? editions[0];
    const authorSortName = recent.catalogAuthor ?? recent.author;
    return {
      key, editions, recent, readings,
      title: recent.catalogTitle ?? recent.title,
      authorSortName,
      author: authorSortName ? displayGutenbergAuthor(authorSortName) : null,
      original: recent.originalLang ?? recent.srcLang,
    };
  });
}

export type LibraryWork = ReturnType<typeof groupLibraryWorks>[number];

// Match the reader until a study side is saved for this pair.
export function readingLanguages(document: LibraryDocument, bookmark: LibraryWork["readings"][number] | undefined, preferences: ReadingPreferences) {
  if (!bookmark) return { reading: document.srcLang, reference: undefined };
  const studyOriginal = bookmark.studyOriginal ?? readsOriginalByDefault(document.srcLang, bookmark.tgtLang, preferences);
  return studyOriginal
    ? { reading: document.srcLang, reference: bookmark.tgtLang }
    : { reading: bookmark.tgtLang, reference: document.srcLang };
}
