import { CAPABILITIES, LANGUAGES, LANGUAGE_ORDER, type TextLang } from "./languages.generated";

export { LANGUAGE_ORDER, type TextLang };
// Existing catalog screens use this name. PDF, detection and UI have independent lists.
export const TRANSLATION_LANGS = enabledLanguages("catalog");

export function supportsLanguage(feature: keyof typeof CAPABILITIES, code?: string) {
  return CAPABILITIES[feature].some(language => language === code);
}

export function isContentLanguage(code: string | undefined): code is TextLang {
  return !!code && Object.prototype.hasOwnProperty.call(LANGUAGES, code);
}

export function enabledLanguages<K extends keyof typeof CAPABILITIES>(feature: K) {
  const codes: readonly (typeof CAPABILITIES)[K][number][] = CAPABILITIES[feature];
  return codes.filter(code => LANGUAGES[code].enabled);
}

const ranks = new Map<string, number>(LANGUAGE_ORDER.map((code, index) => [code, index]));

export function compareLanguages(a: string, b: string) {
  return (ranks.get(a) ?? ranks.size) - (ranks.get(b) ?? ranks.size);
}
