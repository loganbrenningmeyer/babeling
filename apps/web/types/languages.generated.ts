// Generated from config/languages.json by scripts/generate_languages.py. Do not edit.
export const LANGUAGE_ORDER = ["en", "es", "fr", "de", "it", "ja", "ko", "ar", "pt"] as const;
export type TextLang = (typeof LANGUAGE_ORDER)[number];
export const JAPANESE_BETA = process.env.NEXT_PUBLIC_JAPANESE_BETA === "1";
export const KOREAN_BETA = process.env.NEXT_PUBLIC_KOREAN_BETA === "1";
export const ARABIC_BETA = process.env.NEXT_PUBLIC_ARABIC_BETA === "1";
export const PORTUGUESE_BETA = process.env.NEXT_PUBLIC_PORTUGUESE_BETA === "1";
export const LANGUAGES = {
  en: {"native": "English", "direction": "ltr", "palette": "blue", "enabled": true},
  es: {"native": "Español", "direction": "ltr", "palette": "amber", "enabled": true},
  fr: {"native": "Français", "direction": "ltr", "palette": "rose", "enabled": true},
  de: {"native": "Deutsch", "direction": "ltr", "palette": "violet", "enabled": true},
  it: {"native": "Italiano", "direction": "ltr", "palette": "emerald", "enabled": true},
  ja: {"native": "日本語", "direction": "ltr", "palette": "roseDark", "enabled": JAPANESE_BETA},
  ko: {"native": "한국어", "direction": "ltr", "palette": "pink", "enabled": KOREAN_BETA},
  ar: {"native": "العربية", "direction": "rtl", "palette": "cyan", "enabled": ARABIC_BETA},
  pt: {"native": "Português (Brasil)", "direction": "ltr", "palette": "teal", "enabled": PORTUGUESE_BETA},
} as const;
export const CAPABILITIES = {
  catalog: ["en", "es", "fr", "de", "it"],
  dictionaryExplorer: ["en", "es", "fr", "de", "it", "ar"],
  eld: ["en", "es", "fr", "de", "it", "pt"],
  epub: ["en", "es", "fr", "de", "it", "ja", "ko", "ar", "pt"],
  inlineWords: ["ja", "ko", "ar"],
  interface: ["en", "es", "fr", "de", "it", "ar", "pt"],
  keyboardStudy: ["ja", "ko", "ar"],
  listeningRecall: ["en", "es", "fr", "de", "it", "ar", "pt"],
  morphology: ["ja", "ko", "pt"],
  pdf: ["en", "es", "fr", "de", "it"],
  txt: ["en", "es", "fr", "de", "it", "ja", "ko", "ar", "pt"],
} as const;
export const IMPORT_ALIASES = new Map<string, TextLang>([["jpn", "ja"], ["kor", "ko"], ["ara", "ar"], ["por", "pt"]]);
