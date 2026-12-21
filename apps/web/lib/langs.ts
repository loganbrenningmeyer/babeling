import { IMPORT_ALIASES } from "@/types/languages.generated";
import { LANG_COLOR_BY_CODE } from "@/types/langs";
import { enabledLanguages, isContentLanguage, supportsLanguage } from "@/types/languageOrder";

const choicesByKind = {
  txt: enabledLanguages("txt"),
  epub: enabledLanguages("epub"),
  pdf: enabledLanguages("pdf"),
  catalog: enabledLanguages("catalog"),
};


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

function importKind(kind?: string) {
  return kind === "txt" || kind === "epub" || kind === "pdf" ? kind : "catalog";
}

export function importLanguageCode(value: string | null | undefined, choices: readonly string[]) {
  const code = value?.trim().toLowerCase().split(/[-_]/)[0];
  if (!code) return undefined;
  const canonical = IMPORT_ALIASES.get(code) ?? code;
  return choices.find(language => language === canonical);
}

export function importLanguages(kind?: string, source?: string): readonly string[] {
  const choices = choicesByKind[importKind(kind)];
  // A saved beta original may be resumed even when creating new pairs is disabled.
  if (isContentLanguage(source) && !choices.some(code => code === source)) return [];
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
  // Saved beta readings remain accessible when new beta imports are paused.
  const explicit = isContentLanguage(requested) && document.srcLang !== requested &&
    supportsLanguage(importKind(kind), requested) ? requested : valid(requested);
  if (explicit) return explicit;
  // A translated catalog edition is paired with the book's original.
  const original = document.catalogBookId && valid(document.originalLang);
  if (original) return original;
  if (preferencesLoading) return "";
  return valid(preferredReference) ?? valid(preferredReading) ?? (document.srcLang === "en" ? "es" : "en");
}
