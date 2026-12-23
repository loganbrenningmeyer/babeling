import { enabledLanguages, isContentLanguage, type TextLang } from "./languageOrder";
import { LANG_COLOR_BY_CODE } from "./languages.generated";
import { toUiLang } from "@/app/i18n/messages";

export { TRANSLATION_LANGS, type TextLang } from "./languageOrder";
export { ARABIC_BETA, JAPANESE_BETA, KOREAN_BETA, PORTUGUESE_BETA } from "./languages.generated";
export const TEXT_LANGS: readonly TextLang[] = enabledLanguages("txt");

// Saved readings keep their identity even when new imports are off.
export function contentCode(code: string) {
  return isContentLanguage(code) ? code : toUiLang(code);
}

export { LANG_COLOR_BY_CODE };

const FALLBACK_LANG_SELECT_COLORS = {
  border: "border-foreground/20",
  chip: "bg-foreground text-background border-foreground",
  focusBorder: "focus-visible:border-foreground/20 dark:focus-visible:border-foreground/20",
  bg: "bg-background/20",
  hoverBg: "hover:bg-background/20 dark:hover:bg-background/20",
  text: "text-foreground",
};

/**************************
 * `getLangSelectColors()`
 * -- Border / background classes used by any control that represents a
 *    language choice (source & target selects, language filter buttons)
 **************************/
export function getLangSelectColors(lang: string) {
  const colors = LANG_COLOR_BY_CODE[contentCode(lang)];
  if (!colors) return FALLBACK_LANG_SELECT_COLORS;

  return {
    border: colors.border,
    chip: colors.chip,
    focusBorder: colors.focusBorder,
    bg: colors.bg,
    hoverBg: colors.hoverBg,
    text: colors.text,
  };
}
