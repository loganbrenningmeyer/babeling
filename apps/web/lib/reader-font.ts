// Keep the existing storage key for the default serif across saved sessions.
export const readerFonts = {
  lora: { label: "Newsreader", className: "font-serif" },
  "eb-garamond": { label: "EB Garamond", className: "font-[family-name:var(--font-eb-garamond),serif]" },
  "literata": { label: "Literata", className: "font-[family-name:var(--font-literata),serif]" },
  "atkinson-hyperlegible": { label: "Atkinson Hyperlegible", className: "font-[family-name:var(--font-atkinson-hyperlegible),sans-serif]" },
  "source-sans-3": { label: "Source Sans 3", className: "font-[family-name:var(--font-source-sans),sans-serif]" },
  inter: { label: "Inter", className: "font-[family-name:var(--font-inter),sans-serif]" },
} as const;

export type ReaderFont = keyof typeof readerFonts;

export const readerFontGroups = [
  { family: "serif", fonts: ["lora", "eb-garamond", "literata"] },
  { family: "sansSerif", fonts: ["inter", "source-sans-3", "atkinson-hyperlegible"] },
] as const satisfies readonly { family: string; fonts: readonly ReaderFont[] }[];

export function isReaderFont(value: unknown): value is ReaderFont {
  return typeof value === "string" && Object.hasOwn(readerFonts, value);
}

export function savedReaderFont(value: unknown): ReaderFont {
  if (value === "dm-sans") return "inter";
  if (value === "georgia") return "literata";
  if (value === "spectral") return "eb-garamond";
  return isReaderFont(value) ? value : "lora";
}
