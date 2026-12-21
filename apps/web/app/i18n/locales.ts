import { enabledLanguages, isContentLanguage } from "../../types/languageOrder";
import { LANGUAGES } from "../../types/languages.generated";

export { ARABIC_BETA } from "../../types/languages.generated";
export const UI_LANGS = enabledLanguages("interface");
export const uiDirection = (lang: string) => isContentLanguage(lang) ? LANGUAGES[lang].direction : "ltr";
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
