// Keep the existing storage key for the default serif across saved sessions.
export const readerFonts = {
  lora: { label: "Paperback serif", className: "font-reading" },
  georgia: { label: "Georgia", className: "font-[family-name:Georgia,serif]" },
  spectral: { label: "Spectral", className: "font-[family-name:var(--font-spectral),serif]" },
  "dm-sans": { label: "DM Sans", className: "font-[family-name:var(--font-dm_sans),sans-serif]" },
  "source-sans-3": { label: "Source Sans 3", className: "font-[family-name:var(--font-source-sans),sans-serif]" },
  inter: { label: "Inter", className: "font-[family-name:var(--font-inter),sans-serif]" },
} as const;

export type ReaderFont = keyof typeof readerFonts;

export const readerFontGroups = [
  { family: "serif", fonts: ["lora", "georgia", "spectral"] },
  { family: "sansSerif", fonts: ["dm-sans", "source-sans-3", "inter"] },
] as const satisfies readonly { family: string; fonts: readonly ReaderFont[] }[];

export function isReaderFont(value: unknown): value is ReaderFont {
  return typeof value === "string" && Object.hasOwn(readerFonts, value);
}
