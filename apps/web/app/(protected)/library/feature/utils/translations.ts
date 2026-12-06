import type { LibraryTranslation } from "../types/translation";

/**************************
 * `getMostRecentTranslation()`
 * -- Returns the most recently opened translation from a list of LibraryTranslations
 **************************/
export function getMostRecentTranslation(
  translations: LibraryTranslation[]
): LibraryTranslation | null {
  return translations
    // An entry without a timestamp cannot be selected as the most recently read.
    .filter((t) => t.lastOpenedAt)
    .reduce<LibraryTranslation | null>((latest, t) => {
      if (!latest) return t;
      return new Date(t.lastOpenedAt!).getTime() > new Date(latest.lastOpenedAt!).getTime()
        ? t
        : latest;
    }, null);
}

export function readingHref(documentId: number, translation?: Pick<LibraryTranslation, "currentPageNumber" | "tgtLang"> | null) {
  const path = `/documents/${documentId}`;
  if (!translation) return path;
  const query = new URLSearchParams({ page: String(translation.currentPageNumber), tgt: translation.tgtLang });
  return `${path}?${query}`;
}
