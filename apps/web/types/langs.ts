import { enabledLanguages, isContentLanguage, LANGUAGE_ORDER, type TextLang } from "./languageOrder";
import { LANGUAGES } from "./languages.generated";
import { toUiLang } from "@/app/i18n/messages";

export { TRANSLATION_LANGS, type TextLang } from "./languageOrder";
export { ARABIC_BETA, JAPANESE_BETA, KOREAN_BETA, PORTUGUESE_BETA } from "./languages.generated";
export const TEXT_LANGS: readonly TextLang[] = enabledLanguages("txt");

// Saved readings keep their identity even when new imports are off.
export function contentCode(code: string) {
  return isContentLanguage(code) ? code : toUiLang(code);
}

// Keep badge, reader highlight, and library colors together for each language.
const PALETTES = {
  roseDark: {
    bg: "bg-rose-50 dark:bg-rose-500/15",
    chip: "bg-rose-700 text-white border-rose-700 dark:bg-rose-400 dark:text-rose-950 dark:border-rose-300",
    hoverBg: "hover:bg-rose-50 dark:hover:bg-rose-500/15",
    text: "text-rose-700 dark:text-rose-300",
    accent: "bg-rose-600/40 dark:bg-rose-400/18",
    border: "border-rose-700/40 dark:border-rose-400/35",
    focusBorder: "focus-visible:border-rose-700/40 dark:focus-visible:border-rose-400/35",
    hoverBorder:
      "group-hover/doc-front:border-rose-700/40 group-focus-visible/doc-front:border-rose-700/40 dark:group-hover/doc-front:border-rose-400/35 dark:group-focus-visible/doc-front:border-rose-400/35",
    glossaryHoverBorder:
      "group-hover/gloss-front:border-rose-700/40 group-focus-visible/gloss-front:border-rose-700/40 dark:group-hover/gloss-front:border-rose-400/35 dark:group-focus-visible/gloss-front:border-rose-400/35",
    stroke: "stroke-rose-700 dark:stroke-rose-300",
    progress: "bg-rose-700 dark:bg-rose-400",
    partnerHighlight: "bg-rose-400/10",
    highlight: "bg-rose-400/20 hover:bg-rose-400/20 dark:bg-rose-400/20 dark:hover:bg-rose-400/20",
  },
  pink: {
    bg: "bg-pink-50 dark:bg-pink-500/15",
    chip: "bg-pink-700 text-white border-pink-700 dark:bg-pink-400 dark:text-pink-950 dark:border-pink-300",
    hoverBg: "hover:bg-pink-50 dark:hover:bg-pink-500/15",
    text: "text-pink-700 dark:text-pink-300",
    accent: "bg-pink-600/40 dark:bg-pink-400/18",
    border: "border-pink-700/40 dark:border-pink-400/35",
    focusBorder: "focus-visible:border-pink-700/40 dark:focus-visible:border-pink-400/35",
    hoverBorder:
      "group-hover/doc-front:border-pink-700/40 group-focus-visible/doc-front:border-pink-700/40 dark:group-hover/doc-front:border-pink-400/35 dark:group-focus-visible/doc-front:border-pink-400/35",
    glossaryHoverBorder:
      "group-hover/gloss-front:border-pink-700/40 group-focus-visible/gloss-front:border-pink-700/40 dark:group-hover/gloss-front:border-pink-400/35 dark:group-focus-visible/gloss-front:border-pink-400/35",
    stroke: "stroke-pink-700 dark:stroke-pink-300",
    progress: "bg-pink-700 dark:bg-pink-400",
    partnerHighlight: "bg-pink-400/10",
    highlight: "bg-pink-400/20 hover:bg-pink-400/20 dark:bg-pink-400/20 dark:hover:bg-pink-400/20",
  },
  cyan: {
    bg: "bg-cyan-50 dark:bg-cyan-500/15",
    chip: "bg-cyan-700 text-white border-cyan-700 dark:bg-cyan-400 dark:text-cyan-950 dark:border-cyan-300",
    hoverBg: "hover:bg-cyan-50 dark:hover:bg-cyan-500/15",
    text: "text-cyan-700 dark:text-cyan-300",
    accent: "bg-cyan-600/40 dark:bg-cyan-400/18",
    border: "border-cyan-700/40 dark:border-cyan-400/35",
    focusBorder: "focus-visible:border-cyan-700/40 dark:focus-visible:border-cyan-400/35",
    hoverBorder:
      "group-hover/doc-front:border-cyan-700/40 group-focus-visible/doc-front:border-cyan-700/40 dark:group-hover/doc-front:border-cyan-400/35 dark:group-focus-visible/doc-front:border-cyan-400/35",
    glossaryHoverBorder:
      "group-hover/gloss-front:border-cyan-700/40 group-focus-visible/gloss-front:border-cyan-700/40 dark:group-hover/gloss-front:border-cyan-400/35 dark:group-focus-visible/gloss-front:border-cyan-400/35",
    stroke: "stroke-cyan-700 dark:stroke-cyan-300",
    progress: "bg-cyan-700 dark:bg-cyan-400",
    partnerHighlight: "bg-cyan-400/10",
    highlight: "bg-cyan-400/20 hover:bg-cyan-400/20 dark:bg-cyan-400/20 dark:hover:bg-cyan-400/20",
  },
  blue: {
    bg: "bg-blue-50 dark:bg-blue-500/15",
    chip: "bg-blue-600 text-white border-blue-700 dark:bg-blue-400 dark:text-blue-950 dark:border-blue-300",
    hoverBg: "hover:bg-blue-50 dark:hover:bg-blue-500/15",
    text: "text-blue-700 dark:text-blue-300",
    accent: "bg-blue-600/40 dark:bg-blue-400/18",
    border: "border-blue-700/40 dark:border-blue-400/35",
    focusBorder: "focus-visible:border-blue-700/40 dark:focus-visible:border-blue-400/35",
    hoverBorder:
      "group-hover/doc-front:border-blue-700/40 group-focus-visible/doc-front:border-blue-700/40 dark:group-hover/doc-front:border-blue-400/35 dark:group-focus-visible/doc-front:border-blue-400/35",
    glossaryHoverBorder:
      "group-hover/gloss-front:border-blue-700/40 group-focus-visible/gloss-front:border-blue-700/40 dark:group-hover/gloss-front:border-blue-400/35 dark:group-focus-visible/gloss-front:border-blue-400/35",
    stroke: "stroke-blue-700 dark:stroke-blue-300",
    progress: "bg-blue-700 dark:bg-blue-400",
    partnerHighlight: "bg-blue-400/10",
    highlight: "bg-blue-400/20 hover:bg-blue-400/20 dark:bg-blue-400/20 dark:hover:bg-blue-400/20",
  },
  rose: {
    bg: "bg-rose-50 dark:bg-rose-500/15",
    chip: "bg-rose-600 text-white border-rose-700 dark:bg-rose-400 dark:text-rose-950 dark:border-rose-300",
    hoverBg: "hover:bg-rose-50 dark:hover:bg-rose-500/15",
    text: "text-rose-700 dark:text-rose-300",
    accent: "bg-rose-600/40 dark:bg-rose-400/18",
    border: "border-rose-700/40 dark:border-rose-400/35",
    focusBorder: "focus-visible:border-rose-700/40 dark:focus-visible:border-rose-400/35",
    hoverBorder:
      "group-hover/doc-front:border-rose-700/40 group-focus-visible/doc-front:border-rose-700/40 dark:group-hover/doc-front:border-rose-400/35 dark:group-focus-visible/doc-front:border-rose-400/35",
    glossaryHoverBorder:
      "group-hover/gloss-front:border-rose-700/40 group-focus-visible/gloss-front:border-rose-700/40 dark:group-hover/gloss-front:border-rose-400/35 dark:group-focus-visible/gloss-front:border-rose-400/35",
    stroke: "stroke-rose-700 dark:stroke-rose-300",
    progress: "bg-rose-700 dark:bg-rose-400",
    partnerHighlight: "bg-rose-400/10",
    highlight: "bg-rose-400/20 hover:bg-rose-400/20 dark:bg-rose-400/20 dark:hover:bg-rose-400/20",
  },
  amber: {
    bg: "bg-amber-50 dark:bg-amber-500/15",
    chip: "bg-amber-700 text-white border-amber-800 dark:bg-amber-400 dark:text-amber-950 dark:border-amber-300",
    hoverBg: "hover:bg-amber-50 dark:hover:bg-amber-500/15",
    text: "text-amber-700 dark:text-amber-300",
    accent: "bg-amber-600/40 dark:bg-amber-400/18",
    border: "border-amber-700/40 dark:border-amber-400/35",
    focusBorder: "focus-visible:border-amber-700/40 dark:focus-visible:border-amber-400/35",
    hoverBorder:
      "group-hover/doc-front:border-amber-700/40 group-focus-visible/doc-front:border-amber-700/40 dark:group-hover/doc-front:border-amber-400/35 dark:group-focus-visible/doc-front:border-amber-400/35",
    glossaryHoverBorder:
      "group-hover/gloss-front:border-amber-700/40 group-focus-visible/gloss-front:border-amber-700/40 dark:group-hover/gloss-front:border-amber-400/35 dark:group-focus-visible/gloss-front:border-amber-400/35",
    stroke: "stroke-amber-600 dark:stroke-amber-300",
    progress: "bg-amber-600 dark:bg-amber-400",
    partnerHighlight: "bg-amber-400/10",
    highlight: "bg-amber-400/20 hover:bg-amber-400/20 dark:bg-amber-400/20 dark:hover:bg-amber-400/20",
  },
  emerald: {
    bg: "bg-emerald-50 dark:bg-emerald-500/15",
    chip: "bg-emerald-700 text-white border-emerald-800 dark:bg-emerald-400 dark:text-emerald-950 dark:border-emerald-300",
    hoverBg: "hover:bg-emerald-50 dark:hover:bg-emerald-500/15",
    text: "text-emerald-700 dark:text-emerald-300",
    accent: "bg-emerald-600/40 dark:bg-emerald-400/18",
    border: "border-emerald-700/40 dark:border-emerald-400/35",
    focusBorder: "focus-visible:border-emerald-700/40 dark:focus-visible:border-emerald-400/35",
    hoverBorder:
      "group-hover/doc-front:border-emerald-700/40 group-focus-visible/doc-front:border-emerald-700/40 dark:group-hover/doc-front:border-emerald-400/35 dark:group-focus-visible/doc-front:border-emerald-400/35",
    glossaryHoverBorder:
      "group-hover/gloss-front:border-emerald-700/40 group-focus-visible/gloss-front:border-emerald-700/40 dark:group-hover/gloss-front:border-emerald-400/35 dark:group-focus-visible/gloss-front:border-emerald-400/35",
    stroke: "stroke-emerald-700 dark:stroke-emerald-300",
    progress: "bg-emerald-700 dark:bg-emerald-400",
    partnerHighlight: "bg-emerald-400/10",
    highlight: "bg-emerald-400/20 hover:bg-emerald-400/20 dark:bg-emerald-400/20 dark:hover:bg-emerald-400/20",
  },
  teal: {
    bg: "bg-teal-50 dark:bg-teal-500/15",
    chip: "bg-teal-700 text-white border-teal-800 dark:bg-teal-400 dark:text-teal-950 dark:border-teal-300",
    hoverBg: "hover:bg-teal-50 dark:hover:bg-teal-500/15",
    text: "text-teal-700 dark:text-teal-300",
    accent: "bg-teal-600/40 dark:bg-teal-400/18",
    border: "border-teal-700/40 dark:border-teal-400/35",
    focusBorder: "focus-visible:border-teal-700/40 dark:focus-visible:border-teal-400/35",
    hoverBorder:
      "group-hover/doc-front:border-teal-700/40 group-focus-visible/doc-front:border-teal-700/40 dark:group-hover/doc-front:border-teal-400/35 dark:group-focus-visible/doc-front:border-teal-400/35",
    glossaryHoverBorder:
      "group-hover/gloss-front:border-teal-700/40 group-focus-visible/gloss-front:border-teal-700/40 dark:group-hover/gloss-front:border-teal-400/35 dark:group-focus-visible/gloss-front:border-teal-400/35",
    stroke: "stroke-teal-700 dark:stroke-teal-300",
    progress: "bg-teal-700 dark:bg-teal-400",
    partnerHighlight: "bg-teal-400/10",
    highlight: "bg-teal-400/20 hover:bg-teal-400/20 dark:bg-teal-400/20 dark:hover:bg-teal-400/20",
  },
  violet: {
    bg: "bg-violet-50 dark:bg-violet-500/15",
    chip: "bg-violet-600 text-white border-violet-700 dark:bg-violet-400 dark:text-violet-950 dark:border-violet-300",
    hoverBg: "hover:bg-violet-50 dark:hover:bg-violet-500/15",
    text: "text-violet-700 dark:text-violet-300",
    accent: "bg-violet-600/40 dark:bg-violet-400/18",
    border: "border-violet-700/40 dark:border-violet-400/35",
    focusBorder: "focus-visible:border-violet-700/40 dark:focus-visible:border-violet-400/35",
    hoverBorder:
      "group-hover/doc-front:border-violet-700/40 group-focus-visible/doc-front:border-violet-700/40 dark:group-hover/doc-front:border-violet-400/35 dark:group-focus-visible/doc-front:border-violet-400/35",
    glossaryHoverBorder:
      "group-hover/gloss-front:border-violet-700/40 group-focus-visible/gloss-front:border-violet-700/40 dark:group-hover/gloss-front:border-violet-400/35 dark:group-focus-visible/gloss-front:border-violet-400/35",
    stroke: "stroke-violet-700 dark:stroke-violet-300",
    progress: "bg-violet-700 dark:bg-violet-400",
    partnerHighlight: "bg-violet-400/10",
    highlight: "bg-violet-400/20 hover:bg-violet-400/20 dark:bg-violet-400/20 dark:hover:bg-violet-400/20",
  },
} as const;

export const LANG_COLOR_BY_CODE = Object.fromEntries(
  LANGUAGE_ORDER.map(code => [code, PALETTES[LANGUAGES[code].palette]]),
) as { [K in TextLang]: (typeof PALETTES)[(typeof LANGUAGES)[K]["palette"]] };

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
