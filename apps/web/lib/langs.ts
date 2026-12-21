import { LANG_COLOR_BY_CODE, TRANSLATION_LANGS } from "@/types/langs";


// Lookup uses the exact language code. Callers can choose their own fallback.
export function getLangColors(lang: string) {
  return LANG_COLOR_BY_CODE[lang as keyof typeof LANG_COLOR_BY_CODE];
}

export function readsOriginalByDefault(source: string | undefined, target: string, uiLang: string) {
  return target.toLowerCase().split("-")[0] === uiLang
    && source?.toLowerCase().split("-")[0] !== uiLang;
}

// Library links can omit the target after a progress reset, or contain an old invalid bookmark.
export function readerTargetLanguage(
  document: { srcLang: string; originalLang: string | null; catalogBookId: string | null; sourceKind?: string } | null,
  requested: string | undefined,
  preferredReference: string | null,
  preferredReading: string | null,
  preferencesLoading: boolean,
): string {
  if (!document) return "";
  const valid = (code: string | null | undefined) => TRANSLATION_LANGS.find(lang =>
    lang === code && lang !== document.srcLang);
  const explicit = requested === "ar" && document.srcLang !== "ar" && !document.catalogBookId && document.sourceKind === "txt" ? "ar" : valid(requested);
  if (explicit) return explicit;
  // A translated catalog edition is paired with the book's original.
  const original = document.catalogBookId && valid(document.originalLang);
  if (original) return original;
  if (preferencesLoading) return "";
  return valid(preferredReference) ?? valid(preferredReading) ?? (document.srcLang === "en" ? "es" : "en");
}
