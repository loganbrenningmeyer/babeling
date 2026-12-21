export const ARABIC_BETA = process.env.NEXT_PUBLIC_ARABIC_BETA === "1";
const defaults = ["en", "es", "fr", "de", "it"] as const;
export const UI_LANGS = ARABIC_BETA ? [...defaults, "ar"] as const : defaults;
export const uiDirection = (lang: string) => lang === "ar" ? "rtl" : "ltr";
export type UiLang = (typeof UI_LANGS)[number];

export function isUiLang(value: string): value is UiLang {
  return UI_LANGS.some(code => code === value);
}

// Match browser preferences in priority order, including regional variants.
export function browserUiLanguage(header: string | null): UiLang {
  const choices = (header ?? "").split(",").map(entry => {
    const [tag, weight] = entry.trim().toLowerCase().split(/\s*;\s*q=/);
    return { lang: tag.split("-")[0], priority: weight === undefined ? 1 : Number(weight) };
  });
  for (const { lang, priority } of choices.sort((a, b) => b.priority - a.priority)) {
    if (priority > 0 && priority <= 1 && isUiLang(lang)) return lang;
  }
  return "en";
}
