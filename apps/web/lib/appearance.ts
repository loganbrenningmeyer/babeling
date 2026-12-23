export type ThemePref = "system" | "light" | "dark";

export function isTheme(value: unknown): value is ThemePref {
  return value === "light" || value === "dark" || value === "system";
}

export const pageStyles = ["softWhite", "paper", "dark"] as const;
export type ReaderPageStyle = typeof pageStyles[number];
export type ReaderPageStylePreference = ReaderPageStyle | "followApp";

export const readerStyleKey = "babeling.readerPageStyle";

export function readPageStyle(value: string | null | undefined): ReaderPageStylePreference {
  return pageStyles.find(style => style === value) ?? "followApp";
}

export function saveAppearanceCookie(key: string, value: string) {
  try {
    document.cookie = `${key}=${value}; Path=/; Max-Age=31536000; SameSite=Lax`;
  } catch { /* Keep the current theme when device storage is blocked. */ }
}

export const alignmentHighlightClass = "bg-index-blue/[0.14] dark:bg-index-blue/20";
export const definitionSelectionClass = "bg-paper-selection dark:bg-amber-400/30";
