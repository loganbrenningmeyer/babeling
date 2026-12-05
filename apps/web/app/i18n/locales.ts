export const UI_LANGS = ["en", "es", "fr", "de", "it"] as const;
export type UiLang = (typeof UI_LANGS)[number];

export function isUiLang(value: string): value is UiLang {
  return UI_LANGS.includes(value as UiLang);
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
