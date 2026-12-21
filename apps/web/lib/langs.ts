import { LANG_COLOR_BY_CODE, TEXT_LANGS, TRANSLATION_LANGS } from "@/types/langs";


// Lookup uses the exact language code. Callers can choose their own fallback.
export function getLangColors(lang: string) {
  return LANG_COLOR_BY_CODE[lang as keyof typeof LANG_COLOR_BY_CODE];
}

export type ReadingPreferences = {
  uiLang: string;
  srcLang: string | null; // preferred reference
  tgtLang: string | null; // preferred reading
};

// Callers apply any saved direction first. The interface is only a fallback.
export function readsOriginalByDefault(source: string | undefined, target: string, preferences: ReadingPreferences) {
  const original = source?.toLowerCase().split("-")[0];
  const translation = target.toLowerCase().split("-")[0];
  const { tgtLang: reading, srcLang: reference, uiLang } = preferences;
  if (reading && (reading === original || reading === translation)) return reading === original;
  if (reference && (reference === original || reference === translation)) return reference === translation;
  return translation === uiLang && original !== uiLang;
}

function allowsArabic(kind?: string) {
  return kind === "txt" || kind === "epub";
}

export function importLanguages(kind?: string, source?: string): readonly string[] {
  const choices = allowsArabic(kind) ? TEXT_LANGS : TRANSLATION_LANGS;
  // A saved Arabic original may be resumed even when creating new pairs is disabled.
  if (source === "ar" && !choices.some(code => code === source)) return [];
  return choices;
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
  const kind = document.catalogBookId ? undefined : document.sourceKind;
  const choices = importLanguages(kind);
  const valid = (code: string | null | undefined) => choices.find(lang =>
    lang === code && lang !== document.srcLang);
  // Saved Arabic readings remain accessible when new beta imports are paused.
  const explicit = requested === "ar" && document.srcLang !== "ar" && allowsArabic(kind) ? "ar" : valid(requested);
  if (explicit) return explicit;
  // A translated catalog edition is paired with the book's original.
  const original = document.catalogBookId && valid(document.originalLang);
  if (original) return original;
  if (preferencesLoading) return "";
  return valid(preferredReference) ?? valid(preferredReading) ?? (document.srcLang === "en" ? "es" : "en");
}
