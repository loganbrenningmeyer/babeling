// The saved preference key selects both the display label and the reader's font class.
export const readerFonts = {
  lora: { label: "Lora", className: "font-reading" },
  "dm-sans": { label: "DM Sans", className: "font-ui" },
  georgia: { label: "Georgia", className: "font-[family-name:Georgia,serif]" },
} as const;

export type ReaderFont = keyof typeof readerFonts;

export function isReaderFont(value: unknown): value is ReaderFont {
  return typeof value === "string" && Object.hasOwn(readerFonts, value);
}
