import { getLangColors } from "@/lib/langs";
import type { TRANSLATION_LANGS } from "@/types/langs";

const languageFlags = {
  en: "🇬🇧",
  fr: "🇫🇷",
  es: "🇪🇸",
  de: "🇩🇪",
  it: "🇮🇹",
} satisfies Record<(typeof TRANSLATION_LANGS)[number], string>;

export const languageTriggerClass = `inline-flex cursor-pointer gap-1 rounded-sm border-0 px-0.5 py-0
  text-[length:inherit] leading-[inherit] font-semibold hover:underline
  decoration-current decoration-1 underline-offset-4 shadow-none
  focus-visible:outline-2 focus-visible:outline-ring
  [&_svg:not([class*='text-'])]:text-current
  [&>svg]:size-[0.8em] [&>svg]:stroke-[3] [&>svg]:opacity-100
  data-[state=open]:[&>svg]:rotate-180
  dark:bg-transparent dark:hover:bg-transparent`;

export function LanguageOptionLabel({ code, label, catalogStyle = false }: { code: keyof typeof languageFlags; label: string; catalogStyle?: boolean }) {
  return (
    <span className="inline-flex items-center gap-3 font-sans">
      <span data-language-name="" className={catalogStyle ? `font-mono ${getLangColors(code)?.text ?? ""}` : "decoration-2 underline-offset-4 group-data-[state=checked]:underline"}>{label}</span>
      <span aria-hidden="true">{languageFlags[code]}</span>
    </span>
  );
}
