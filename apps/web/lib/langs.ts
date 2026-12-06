import { LANG_COLOR_BY_CODE } from "@/types/langs";


// Lookup uses the exact language code. Callers can choose their own fallback.
export function getLangColors(lang: string) {
  return LANG_COLOR_BY_CODE[lang as keyof typeof LANG_COLOR_BY_CODE];
}

export function readsOriginalByDefault(source: string | undefined, target: string, uiLang: string) {
  return target.toLowerCase().split("-")[0] === uiLang
    && source?.toLowerCase().split("-")[0] !== uiLang;
}
